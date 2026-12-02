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
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .plugin import Plugin

logger = logging.getLogger("signflow.schedule")

DEFAULT_SIGN_TIME = "08:00"
_TIME_FORMAT = "%H:%M"

# 循环按墙钟轮询而不是一觉睡到下一个签到点：一觉最长 24 小时，用户改时间或
# 开关要等到第二天才生效；Windows 休眠回不来还会整轮漏签。30 秒的唤醒代价
# 只有一次 datetime.now()，却能让「改了就生效」和「休眠跨过签到点后补签」都
# 变成自然结果。
POLL_SECONDS = 30.0

# 失败重试的退避上限：持久性故障（磁盘只读、provider 缺失）不能每 30 秒就把
# 所有账号完整签一遍，但也不该像旧实现那样直接放弃一整天。
MAX_BACKOFF_SECONDS = 1800.0

# 签到链路（`sign.py` 的 `today`、账号里的 `last_signed_on`、迁移的 `LastSignDate`）
# 一律按 UTC+8 记日期；调度器算「今天」必须用同一把尺子，否则非东八区机器上
# 两个「今天」会差一天，出现漏签或多跑一轮空签到。
UTC8 = timezone(timedelta(hours=8))


def _now() -> datetime:
    """签到链路的统一时钟基准。"""

    return datetime.now(UTC8)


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
    for row in rows:
        status = str(row.get("status") or "")
        if status == "失败":
            failed += 1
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
    summary = (
        f"共 {len(rows)} 条，失败 {failed} 条"
        if failed
        else f"共 {len(rows)} 条，全部完成"
    )
    return f"{summary}\n" + "\n".join(lines)


async def _sleep(seconds: float) -> None:
    """睡眠入口。单独一层是为了让测试能换掉时钟，而不是去补丁 `asyncio`。"""

    await asyncio.sleep(seconds)


def should_run_now(now: datetime, value: str | None, *, last_run_on: str) -> bool:
    """今天已经过了签到点、而今天还没跑过，就该马上跑。

    `last_run_on` 是「最近一次跑完的日期」（YYYY-MM-DD）。启动时若已过当天的
    签到点，调用方会把它预置成今天，保持「启用插件不会立刻补一次」的旧习惯；
    只有签到点是在循环活着的时候被跨过去的（休眠、时钟跳变）才会补签。
    """

    hour, minute = parse_sign_time(value)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return now >= target and last_run_on != now.strftime("%Y-%m-%d")


class SignScheduler:
    """插件自有每日循环；随插件启用起、停用止。

    循环刻意不挂宿主的背景任务组：宿主拆卸前会 `drain(timeout=0)` 等组内任务
    结束且不会主动取消，常驻的循环会让「停用 / 重载 / 卸载」永远被判定为
    「插件仍有后台任务在运行」。因此这里自己持有任务句柄，停用时取消。
    """

    def __init__(self, plugin: Plugin) -> None:
        self._plugin = plugin
        self._handle: asyncio.Task[None] | None = None
        self._once: asyncio.Task[None] | None = None
        self._last_run_on = ""
        # 循环与「启用后立刻签一轮」是两条路径，同一时刻只能有一条在真跑；
        # 否则签到点前后几秒启用插件会连着空跑两轮（各打一遍 provider 认证）。
        self._run_lock = asyncio.Lock()

    def start(self) -> None:
        """启用时挂起循环；已有循环在跑时不重复启动。"""

        if self._handle is not None and not self._handle.done():
            return
        now = _now()
        settings = self._plugin.sign_settings()
        # 启用时已经过了当天的签到点，就把今天当作「本插件不负责」，等下一个
        # 签到点再说；只有签到点是在循环活着的时候被跨过去的才补签。
        self._last_run_on = (
            now.strftime("%Y-%m-%d")
            if should_run_now(now, settings.time, last_run_on="")
            else ""
        )
        self._handle = asyncio.get_running_loop().create_task(
            self._loop(), name="signflow-daily-sign"
        )

    def trigger_once(self) -> None:
        """立刻跑一轮签到，对应宿主旧版 `RunOnStartup`。

        结果照常落盘与通知；再跑一次由调用方去重，这里只保证不并发。
        """

        if not self._plugin.sign_settings().enabled:
            logger.info("启用后立即签到已跳过：每日自动签到没有开启")
            return
        if self._once is not None and not self._once.done():
            return
        self._once = asyncio.get_running_loop().create_task(
            self._run_once(), name="signflow-startup-sign"
        )

    async def stop(self) -> None:
        """停用/重载前取消循环，避免同一插件留下两条定时链。"""

        handle, self._handle = self._handle, None
        once, self._once = self._once, None
        self._cancel_handles(handle, once)
        for task in (handle, once):
            if task is None or task.done():
                continue
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception as error:  # noqa: BLE001 - 停用不能被残留异常挡住
                logger.warning(f"自动签到任务退出时异常：{error}")

    def _cancel_handles(self, *tasks: asyncio.Task[None] | None) -> None:
        """取消还没结束的任务；已经把句柄取空时也能安全调用。"""

        for task in tasks or (self._handle, self._once):
            if task is not None and not task.done():
                task.cancel()

    async def _loop(self) -> None:
        failures = 0
        while True:
            try:
                settings = self._plugin.sign_settings()
                if not settings.enabled:
                    await _sleep(POLL_SECONDS)
                    continue
                now = _now()
                if should_run_now(now, settings.time, last_run_on=self._last_run_on):
                    await self._sign_once()
                    failures = 0
                    await _sleep(1.0)
                    continue
                # 最多睡 30 秒就重新算一次：改时间、改开关、系统休眠都能立刻反映。
                delay = seconds_until_next_run(now, settings.time)
                await _sleep(min(POLL_SECONDS, max(delay, 1.0)))
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 - 循环要活着，错误进日志
                failures += 1
                delay = min(POLL_SECONDS * 2**failures, MAX_BACKOFF_SECONDS)
                logger.error(
                    f"自动签到失败（连续 {failures} 次），{delay:.0f} 秒后重试：{error}"
                )
                await _sleep(delay)

    async def _sign_once(self) -> None:
        """跑一轮签到、记下这一轮属于哪天、按设置发通知。

        日期在开跑之前取：`sign.py` 也是开跑时算 `today` 并写进账号的
        `last_signed_on`，两边必须同一个日子。若等跑完再取，23:59 起跑、0:01
        结束的一轮会把账号记成 D-1、把调度器记成 D，于是 D 白天被判成「今天
        已经跑过」而整天不签。
        """

        async with self._run_lock:
            settings = self._plugin.sign_settings()
            now = _now()
            if not should_run_now(now, settings.time, last_run_on=self._last_run_on):
                # 排队期间另一条路径已经跑完这一轮，别再空跑一次。
                return
            run_on = now.strftime("%Y-%m-%d")
            results = await self._plugin.run_sign_in(wait=True)
            self._last_run_on = run_on
            if settings.notify and results:
                await self._notify(results)

    async def _run_once(self) -> None:
        """启用后立即签到的那一次；失败只记日志，不影响循环。"""

        try:
            async with self._run_lock:
                settings = self._plugin.sign_settings()
                run_on = _now().strftime("%Y-%m-%d")
                results = await self._plugin.run_sign_in(wait=True)
                self._last_run_on = run_on
                if settings.notify and results:
                    await self._notify(results)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - 一次性补签不该拖垮启用流程
            logger.error(f"启用后立即签到失败：{error}")

    async def _notify(self, results: list[dict[str, object]]) -> None:
        """签到完成后走宿主通知；通知失败只记日志，不影响签到结果。"""

        from auto_mas_core.notify import Notify, NotifyPayload

        try:
            await Notify.send_global(
                NotifyPayload(title="游戏社区签到", text=format_report(results))
            )
        except Exception as error:  # noqa: BLE001 - 通知是旁路
            logger.warning(f"游戏社区签到通知发送失败：{error}")
