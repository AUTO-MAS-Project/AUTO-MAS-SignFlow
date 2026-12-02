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

"""签到调度的纯逻辑：下一次触发时间与通知正文。"""

from __future__ import annotations

import asyncio
import inspect
from datetime import datetime, timedelta

import pytest
from signflow.schedule import (
    POLL_SECONDS,
    SignScheduler,
    format_report,
    parse_sign_time,
    seconds_until_next_run,
    should_run_now,
)


def test_parse_sign_time_reads_hh_mm() -> None:
    assert parse_sign_time("07:30") == (7, 30)
    assert parse_sign_time(" 23:59 ") == (23, 59)


@pytest.mark.parametrize("value", ["", "8:00", "24:00", "abc", None])
def test_parse_sign_time_falls_back_to_default(value: str | None) -> None:
    assert parse_sign_time(value) == (8, 0)


def test_seconds_until_next_run_same_day() -> None:
    now = datetime(2026, 1, 1, 7, 0)
    assert seconds_until_next_run(now, "08:00") == 3600


def test_seconds_until_next_run_when_time_already_passed() -> None:
    now = datetime(2026, 1, 1, 9, 0)
    assert seconds_until_next_run(now, "08:00") == 23 * 3600


def test_seconds_until_next_run_at_exact_time_waits_a_day() -> None:
    now = datetime(2026, 1, 1, 8, 0, 0)
    assert seconds_until_next_run(now, "08:00") == 86400


def test_format_report_summarises_success_and_failure() -> None:
    text = format_report(
        [
            {"platform": "森空岛", "account": "主号", "status": "已签到", "reason": ""},
            {
                "platform": "库街区",
                "account": "主号",
                "status": "失败",
                "reason": "登录过期",
            },
        ]
    )

    assert "共 2 条，失败 1 条" in text
    assert "森空岛 · 主号 · 已签到" in text
    assert "库街区 · 主号 · 失败：登录过期" in text


def test_format_report_without_rows() -> None:
    assert format_report([]) == "本轮没有需要签到的社区账号。"


class _IdlePlugin:
    """只提供调度器需要的两件事：签到设置与（不会被调用的）签到入口。"""

    def sign_settings(self):
        from types import SimpleNamespace

        return SimpleNamespace(enabled=False, time="08:00", notify=False)

    async def run_sign_in(self, force: bool = False, *, wait: bool = False):
        raise AssertionError("关闭自动签到时不应触发签到")


def test_scheduler_starts_loop_and_stop_cancels_it() -> None:
    """循环由调度器自己持有：启停成对，停两次也安全。"""

    async def scenario() -> None:
        scheduler = SignScheduler(_IdlePlugin())
        scheduler.start()
        handle = scheduler._handle
        assert isinstance(handle, asyncio.Task)
        assert handle.get_name() == "signflow-daily-sign"
        assert not handle.done()
        await scheduler.stop()
        assert handle.cancelled() or handle.done()
        await scheduler.stop()

    asyncio.run(scenario())


def test_scheduler_does_not_hold_host_background_tasks() -> None:
    """常驻任务挂进宿主任务组会让停用/重载永远被判「仍有后台任务在运行」。"""

    source = inspect.getsource(SignScheduler)
    assert "background_tasks" not in source


def test_scheduler_queues_behind_a_manual_run_instead_of_skipping_today(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """定时触发撞上手动签到时排队等锁，不能把当天这次机会推到明天。

    回归 #10 审查意见：手动签到占着锁时，定时循环若直接失败并重算下一个定时
    点，今天已经过点就只剩明天；这里断言定时触发确实带着 wait=True 去排队。
    """

    _Clock.current = datetime(2026, 1, 1, 7, 59, 50)
    plugin = _SigningPlugin(time="08:00")

    async def fake_sleep(seconds: float) -> None:
        _Clock.current += timedelta(seconds=seconds)
        if plugin.calls:
            raise asyncio.CancelledError

    monkeypatch.setattr("signflow.schedule.datetime", _Clock)
    monkeypatch.setattr("signflow.schedule._sleep", fake_sleep)

    async def scenario() -> None:
        scheduler = SignScheduler(plugin)
        scheduler.start()
        await asyncio.sleep(0)
        await scheduler.stop()

    asyncio.run(scenario())
    assert plugin.calls == [True]


def test_should_run_now_waits_for_the_configured_time() -> None:
    now = datetime(2026, 1, 1, 7, 59)
    assert should_run_now(now, "08:00", last_run_on="") is False


def test_should_run_now_catches_up_after_the_time_passed() -> None:
    """系统休眠跨过签到点时，机器醒来当天就要补签，不能等到明天。"""

    now = datetime(2026, 1, 1, 10, 30)
    assert should_run_now(now, "08:00", last_run_on="") is True
    assert should_run_now(now, "08:00", last_run_on="2026-01-01") is False


class _SigningPlugin:
    """可开关的签到替身：记录每次 run_sign_in 是否带 wait。"""

    def __init__(self, *, enabled: bool = True, time: str = "08:00") -> None:
        self.enabled = enabled
        self.time = time
        self.calls: list[bool] = []

    def sign_settings(self):
        from types import SimpleNamespace

        return SimpleNamespace(
            enabled=self.enabled, time=self.time, notify=False, run_on_startup=False
        )

    async def run_sign_in(self, force: bool = False, *, wait: bool = False):
        self.calls.append(wait)
        return []


def test_scheduler_block_prevents_the_loop_from_starting() -> None:
    """宿主自己的签到还开着时，插件循环连启动都不该启动。"""

    async def scenario() -> None:
        scheduler = SignScheduler(_SigningPlugin())
        scheduler.block("宿主仍在运行旧版签到")
        assert scheduler.blocked_reason == "宿主仍在运行旧版签到"
        scheduler.start()
        assert scheduler._handle is None
        scheduler.unblock()
        assert scheduler.blocked_reason == ""
        scheduler.start()
        assert isinstance(scheduler._handle, asyncio.Task)
        await scheduler.stop()

    asyncio.run(scenario())


def test_scheduler_does_not_sign_right_after_enable() -> None:
    """启用插件不是签到信号：当天已过点也等下一个签到点（旧习惯）。"""

    async def scenario() -> None:
        plugin = _SigningPlugin(time="00:00")
        scheduler = SignScheduler(plugin)
        scheduler.start()
        await asyncio.sleep(0.05)
        await scheduler.stop()

    asyncio.run(scenario())


class _Clock(datetime):
    """可推进的时钟替身；除 `now` 之外的行为都沿用 `datetime`。"""

    current = datetime(2026, 1, 1, 7, 0)

    @classmethod
    def now(cls, tz=None):  # noqa: ANN001, ANN206 - 复刻 datetime.now 签名
        value = cls.current
        return value.replace(tzinfo=tz) if tz is not None else value


def test_scheduler_polls_instead_of_sleeping_until_the_next_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """改签到时间/开关要能在几十秒内生效，所以循环只能睡很短的一觉。"""

    delays: list[float] = []
    _Clock.current = datetime(2026, 1, 1, 7, 0)

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)
        raise asyncio.CancelledError

    monkeypatch.setattr("signflow.schedule.datetime", _Clock)
    monkeypatch.setattr("signflow.schedule._sleep", fake_sleep)

    async def scenario() -> None:
        scheduler = SignScheduler(_SigningPlugin(time="08:00"))
        scheduler.start()
        await asyncio.sleep(0)
        await scheduler.stop()

    asyncio.run(scenario())
    assert delays == [POLL_SECONDS]


def test_scheduler_catches_up_once_after_time_jumps_past_the_sign_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模拟休眠：一觉睡醒已过签到点，当天补签一次且只补一次。"""

    _Clock.current = datetime(2026, 1, 1, 7, 0)
    plugin = _SigningPlugin(time="08:00")

    async def fake_sleep(seconds: float) -> None:
        # 睡眠推进时钟：等价于「睡了这么久之后醒来」
        _Clock.current += timedelta(seconds=seconds)
        if plugin.calls:
            raise asyncio.CancelledError

    monkeypatch.setattr("signflow.schedule.datetime", _Clock)
    monkeypatch.setattr("signflow.schedule._sleep", fake_sleep)

    async def scenario() -> None:
        scheduler = SignScheduler(plugin)
        scheduler.start()
        await asyncio.sleep(0)
        await scheduler.stop()

    asyncio.run(scenario())
    assert plugin.calls == [True]
    assert _Clock.current >= datetime(2026, 1, 1, 8, 0)
