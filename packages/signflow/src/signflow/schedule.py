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

# 签到与账号日期都以东八区为准：宿主的 LastSignDate 也是 UTC+8，调度器若用
# 本机时区，「今天」就会有两个定义，跨时区机器上会互相覆盖。
UTC8 = timezone(timedelta(hours=8))

# 循环用短睡眠反复看表，而不是一次睡到明天：用户改了签到时间、临时关掉再
# 打开自动签到，都不需要重启插件才能生效。
POLL_SECONDS = 30.0
MAX_BACKOFF_SECONDS = 1800.0

# 一轮全失败时当天最多再试几次。失败不写「今天已跑」，否则一次瞬时故障就
# 会让用户当天等不到自动重试；但也不能无限重试，否则持久故障会在一天里
# 每半分钟打一轮上游。三次之后才记下当天，用户仍可手动强制重签。
MAX_ROUND_ATTEMPTS = 3


def _now() -> datetime:
    """调度器统一的时间基准。"""

    return datetime.now(UTC8)


async def _sleep(seconds: float) -> None:
    """睡眠入口单独拆出来，测试可以替换掉而不必真的等待。"""

    await asyncio.sleep(seconds)


def round_settled(results: Iterable[Mapping[str, object]]) -> bool:
    """整轮是否已有结论：只要有一条不是失败，就不必再重试。

    没有结果（没有需要签到的账号）同样算有结论。
    """

    from .sign import SETTLED_STATUSES

    rows = list(results)
    if not rows:
        return True
    return any(str(row.get("status") or "") in SETTLED_STATUSES for row in rows)


def should_run_now(
    now: datetime, value: str | None, *, last_run_on: str | None
) -> bool:
    """判断此刻是否该跑当天这一轮。

    它回答「现在到点了吗」：过了签到点且今天还没跑过就算到点，跑完把日期
    记进 last_run_on，同一天不会重复。
    """

    hour, minute = parse_sign_time(value)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return now >= target and last_run_on != now.strftime("%Y-%m-%d")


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
        # 今天是否已经跑过。启用当天若签到点已过，预置成今天，避免「一启用
        # 就立刻补签」这种用户没要求的动作。
        self._last_run_on: str | None = None
        # 同一天里已经失败过几轮；换天或成功即清零。
        self._failed_rounds = 0
        self._attempt_day: str | None = None
        self._run_lock = asyncio.Lock()

    def start(self) -> None:
        """启用时挂起每日循环；已有循环在跑时不重复启动。"""

        if self._handle is not None and not self._handle.done():
            return
        settings = self._plugin.sign_settings()
        if getattr(settings, "enabled", False):
            now = _now()
            hour, minute = parse_sign_time(settings.time)
            if now >= now.replace(hour=hour, minute=minute, second=0, microsecond=0):
                self._last_run_on = now.strftime("%Y-%m-%d")
        self._handle = asyncio.get_running_loop().create_task(
            self._loop(), name="signflow-daily-sign"
        )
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
            async with self._run_lock:
                results = await self._plugin.run_sign_in(wait=True)
                if self._plugin.sign_settings().notify and results:
                    await self._notify(results)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - 启动签到是旁路
            logger.error(f"启动签到失败：{error}")

    async def _loop(self) -> None:
        """每隔一小段时间看一次表，到点就跑当天这一轮。"""

        failures = 0
        while True:
            try:
                settings = self._plugin.sign_settings()
                if not settings.enabled:
                    await _sleep(POLL_SECONDS)
                    continue
                if should_run_now(_now(), settings.time, last_run_on=self._last_run_on):
                    await self._sign_once()
                failures = 0
                await _sleep(POLL_SECONDS)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 - 循环要活着，错误进日志
                failures += 1
                delay = min(POLL_SECONDS * 2**failures, MAX_BACKOFF_SECONDS)
                logger.error(f"自动签到循环异常，{delay:.0f} 秒后重试：{error}")
                await _sleep(delay)

    async def _sign_once(self) -> None:
        """跑当天这一轮；拿不到锁说明别处正在签，下一次轮询再判断。"""

        async with self._run_lock:
            now = _now()
            settings = self._plugin.sign_settings()
            if not should_run_now(now, settings.time, last_run_on=self._last_run_on):
                return
            # 先固定日期再跑：跨零点的轮次仍算「开始那天」，与 sign.py 按账号
            # 日期去重的口径一致，不会出现调度器记 D、账号记 D-1 的分裂。
            run_on = now.strftime("%Y-%m-%d")
            if self._attempt_day != run_on:
                self._attempt_day = run_on
                self._failed_rounds = 0
            try:
                results = await self._plugin.run_sign_in(wait=True)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 - 失败交给退避重试
                self._settle_or_retry(run_on)
                logger.error(f"自动签到执行失败，稍后重试：{error}")
                return
            if settings.notify and results:
                await self._notify(results)
            if round_settled(results):
                self._failed_rounds = 0
                self._last_run_on = run_on
            else:
                self._settle_or_retry(run_on)

    def _settle_or_retry(self, run_on: str) -> None:
        """失败一轮后决定等一下重试，还是放弃今天。

        只在这一轮没有任何成功结果时调用。重试次数上限压在
        ``MAX_ROUND_ATTEMPTS``，到顶才写「今天已跑」，避免一次瞬时故障就
        占掉用户一整天。
        """

        self._failed_rounds += 1
        if self._failed_rounds < MAX_ROUND_ATTEMPTS:
            logger.warning(
                f"自动签到这一轮没有成功结果，今天还会再试 "
                f"{MAX_ROUND_ATTEMPTS - self._failed_rounds} 次"
            )
            return
        logger.error(
            f"自动签到连续 {self._failed_rounds} 轮没有成功结果，今天不再自动重试"
        )
        self._last_run_on = run_on

    async def _notify(self, results: list[dict[str, object]]) -> None:
        """签到完成后走宿主通知；通知失败只记日志，不影响签到结果。"""

        from auto_mas_core.notify import Notify, NotifyPayload

        try:
            await Notify.send_global(
                NotifyPayload(title="游戏社区签到", text=format_report(results))
            )
        except Exception as error:  # noqa: BLE001 - 通知是旁路
            logger.warning(f"游戏社区签到通知发送失败：{error}")
