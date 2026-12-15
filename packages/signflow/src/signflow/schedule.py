#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of SignFlow.

#   SignFlow is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.

#   SignFlow is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com

"""每日社区签到的调度：算下一次触发时间、跑一轮、汇总通知。"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .plugin import Plugin

logger = logging.getLogger("signflow.schedule")

DEFAULT_SIGN_TIME = "08:00"
_TIME_FORMAT = "%H:%M"


def parse_sign_time(value: str | None) -> tuple[int, int]:
    """把 HH:MM 配置解析成时、分；非法值退回默认时间并留日志。"""

    text = (value or "").strip()
    try:
        parsed = datetime.strptime(text, _TIME_FORMAT)
    except ValueError:
        logger.warning(
            f"签到时间配置无法识别（{text or '空'}），本轮按 {DEFAULT_SIGN_TIME} 处理"
        )
        parsed = datetime.strptime(DEFAULT_SIGN_TIME, _TIME_FORMAT)
    return parsed.hour, parsed.minute


def seconds_until_next_run(now: datetime, value: str | None) -> float:
    """距离下一次触发还有多少秒；正好踩点也算下一次（避免同分钟重复触发）。"""

    hour, minute = parse_sign_time(value)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def format_report(results: Iterable[Mapping[str, object]]) -> str:
    """把签到结果压成通知正文：一行一个平台，失败项单独标出。"""

    rows = list(results)
    if not rows:
        return "本轮没有需要签到的社区账号。"

    lines: list[str] = []
    failed = 0
    pending = 0
    for row in rows:
        status = str(row.get("status") or "")
        if status == "失败":
            failed += 1
        elif status == "待验证":
            pending += 1
        reason = str(row.get("reason") or "").strip()
        head = " · ".join(
            part
            for part in (
                str(row.get("platform") or ""),
                str(row.get("account") or ""),
                status,
            )
            if part
        )
        lines.append(f"{head}：{reason}" if reason else head)
    if failed:
        summary = f"共 {len(rows)} 条，失败 {failed} 条"
    elif pending:
        summary = f"共 {len(rows)} 条，待验证 {pending} 条，其余完成"
    else:
        summary = f"共 {len(rows)} 条，全部完成"
    # 待验证（如米游币触发人机验证）与失败分开计数，但不从标题里丢掉。
    if failed and pending:
        summary += f"，待验证 {pending} 条"
    return f"{summary}\n" + "\n".join(lines)


class SignScheduler:
    """插件自有每日循环；随插件启用起、停用止。

    循环刻意不挂宿主的背景任务组：宿主拆卸前会 `drain(timeout=0)` 等组内任务
    结束且不会主动取消，常驻的循环会让「停用 / 重载 / 卸载」永远被判定为
    「插件仍有后台任务在运行」。因此这里自己持有任务句柄，停用时取消。
    """

    def __init__(self, plugin: Plugin) -> None:
        self._plugin = plugin
        self._handle: asyncio.Task[None] | None = None
        self._startup: asyncio.Task[None] | None = None

    def start(self) -> None:
        """启用时挂起每日循环；已有循环在跑时不重复启动。"""

        if self._handle is not None and not self._handle.done():
            return
        self._handle = asyncio.get_running_loop().create_task(
            self._loop(), name="signflow-daily-sign"
        )
        settings = self._plugin.sign_settings()
        if getattr(settings, "enabled", False) and getattr(
            settings, "run_on_startup", False
        ):
            self._startup = asyncio.get_running_loop().create_task(
                self._run_startup(), name="signflow-startup-sign"
            )

    async def stop(self) -> None:
        """停用/重载前取消循环与启动签到，避免留下孤儿任务。"""

        handles = [
            handle
            for handle in (self._handle, self._startup)
            if handle is not None and not handle.done()
        ]
        self._handle = None
        self._startup = None
        for handle in handles:
            handle.cancel()
        for handle in handles:
            try:
                await handle
            except asyncio.CancelledError:
                pass
            except Exception as error:  # noqa: BLE001 - 停用不能被残留异常挡住
                logger.warning(f"自动签到任务退出时异常：{error}")

    async def _run_startup(self) -> None:
        """启动签到只跑一次，失败进日志，不阻塞插件启用。"""

        try:
            results = await self._plugin.run_sign_in(wait=True)
            if self._plugin.sign_settings().notify and results:
                await self._notify(results)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - 启动签到是旁路
            logger.error(f"启动签到失败：{error}")

    async def _loop(self) -> None:
        while True:
            try:
                settings = self._plugin.sign_settings()
                if not settings.enabled:
                    await asyncio.sleep(60)
                    continue
                await asyncio.sleep(
                    seconds_until_next_run(datetime.now(), settings.time)
                )
                results = await self._plugin.run_sign_in(wait=True)
                if settings.notify and results:
                    await self._notify(results)
                # 同一天重复触发时 run_sign_in 会自行跳过已签账号，这里只兜底防止空转。
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 - 循环要活着，错误进日志
                logger.error(f"自动签到循环异常，60 秒后重试：{error}")
                await asyncio.sleep(60)

    async def _notify(self, results: list[dict[str, object]]) -> None:
        """签到完成后走宿主通知；通知失败只记日志，不影响签到结果。"""

        from auto_mas_core.notify import Notify, NotifyPayload

        try:
            await Notify.send_global(
                NotifyPayload(title="游戏社区签到", text=format_report(results))
            )
        except Exception as error:  # noqa: BLE001 - 通知是旁路
            logger.warning(f"游戏社区签到通知发送失败：{error}")
