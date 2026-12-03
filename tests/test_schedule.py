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
from datetime import datetime

import pytest
import signflow.schedule as schedule_mod
from signflow.schedule import (
    POLL_SECONDS,
    SignScheduler,
    format_report,
    parse_sign_time,
    should_run_now,
)


def test_parse_sign_time_reads_hh_mm() -> None:
    assert parse_sign_time("07:30") == (7, 30)
    assert parse_sign_time(" 23:59 ") == (23, 59)


@pytest.mark.parametrize("value", ["", "8:00", "24:00", "abc", None])
def test_parse_sign_time_falls_back_to_default(value: str | None) -> None:
    assert parse_sign_time(value) == (8, 0)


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
    monkeypatch,
) -> None:
    """定时触发撞上手动签到时排队等锁，不能把当天这次机会推到明天。

    回归 #10 审查意见：手动签到占着锁时，定时循环若直接失败并重算下一个定时
    点，今天已经过点就只剩明天；这里断言定时触发确实带着 wait=True 去排队。
    """

    calls: list[bool] = []

    class _DuePlugin:
        def sign_settings(self):
            from types import SimpleNamespace

            return SimpleNamespace(enabled=True, time="08:00", notify=False)

        async def run_sign_in(self, force: bool = False, *, wait: bool = False):
            calls.append(wait)
            return []

    monkeypatch.setattr("signflow.schedule.should_run_now", lambda *_, **__: True)

    async def scenario() -> None:
        scheduler = SignScheduler(_DuePlugin())
        scheduler.start()
        await asyncio.sleep(0.05)
        await scheduler.stop()

    asyncio.run(scenario())
    assert calls == [True]


def test_scheduler_runs_once_on_startup_when_enabled() -> None:
    """启动触发只在启用且 RunOnStartup 打开时跑一次，停用后取消。"""

    calls: list[bool] = []

    class _StartupPlugin:
        def sign_settings(self):
            from types import SimpleNamespace

            return SimpleNamespace(
                enabled=True, time="08:00", notify=False, run_on_startup=True
            )

        async def run_sign_in(self, force: bool = False, *, wait: bool = False):
            calls.append(wait)
            return []

    async def scenario() -> None:
        scheduler = SignScheduler(_StartupPlugin())
        scheduler.start()
        startup = scheduler._startup
        assert isinstance(startup, asyncio.Task)
        assert startup.get_name() == "signflow-startup-sign"
        await asyncio.sleep(0.05)
        assert startup.done()
        await scheduler.stop()

    asyncio.run(scenario())
    assert calls == [True]


def test_scheduler_does_not_start_when_disabled_even_if_run_on_startup() -> None:
    """关闭自动签到后，旧宿主的启动开关不能把签到重新拉起来。"""

    calls: list[bool] = []

    class _DisabledPlugin:
        def sign_settings(self):
            from types import SimpleNamespace

            return SimpleNamespace(
                enabled=False, time="08:00", notify=False, run_on_startup=True
            )

        async def run_sign_in(self, force: bool = False, *, wait: bool = False):
            calls.append(wait)
            return []

    async def scenario() -> None:
        scheduler = SignScheduler(_DisabledPlugin())
        scheduler.start()
        assert scheduler._startup is None
        await scheduler.stop()

    asyncio.run(scenario())
    assert calls == []


def test_should_run_now_waits_for_the_sign_point() -> None:
    before = datetime(2026, 1, 1, 7, 59, 59)
    after = datetime(2026, 1, 1, 8, 0, 1)
    assert not should_run_now(before, "08:00", last_run_on=None)
    assert should_run_now(after, "08:00", last_run_on=None)


def test_should_run_now_runs_only_once_a_day() -> None:
    now = datetime(2026, 1, 1, 9, 0)
    assert not should_run_now(now, "08:00", last_run_on="2026-01-01")
    assert should_run_now(now, "08:00", last_run_on="2025-12-31")


def test_scheduler_polls_instead_of_sleeping_until_tomorrow(monkeypatch) -> None:
    """签到时间改过以后要立刻生效：循环只能短睡，不能一觉睡到明天。"""

    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)
        if len(delays) >= 3:
            raise asyncio.CancelledError

    monkeypatch.setattr("signflow.schedule._sleep", fake_sleep)

    class _QuietPlugin:
        def sign_settings(self):
            from types import SimpleNamespace

            return SimpleNamespace(enabled=True, time="23:59", notify=False)

        async def run_sign_in(self, force: bool = False, *, wait: bool = False):
            raise AssertionError("还没到签到点，不该跑")

    async def scenario() -> None:
        scheduler = SignScheduler(_QuietPlugin())
        scheduler.start()
        with pytest.raises(asyncio.CancelledError):
            await scheduler._handle

    asyncio.run(scenario())
    assert delays[:2] == [POLL_SECONDS, POLL_SECONDS]


def test_sign_once_records_the_day_the_round_started(monkeypatch) -> None:
    """23:59 起跑、次日 0:01 结束的轮次记在起跑那天，次日还要照常签。"""

    clock = {"now": datetime(2026, 1, 1, 23, 59, 30, tzinfo=schedule_mod.UTC8)}
    calls: list[str] = []

    class _Plugin:
        def sign_settings(self):
            from types import SimpleNamespace

            return SimpleNamespace(enabled=True, time="23:59", notify=False)

        async def run_sign_in(self, force: bool = False, *, wait: bool = False):
            calls.append(clock["now"].strftime("%Y-%m-%d %H:%M"))
            clock["now"] = datetime(2026, 1, 2, 0, 1, tzinfo=schedule_mod.UTC8)
            return []

    monkeypatch.setattr("signflow.schedule._now", lambda: clock["now"])

    async def scenario() -> None:
        scheduler = SignScheduler(_Plugin())
        await scheduler._sign_once()
        assert scheduler._last_run_on == "2026-01-01"
        # 到了 1 月 2 日的同一个时间点，必须还能再跑一轮。
        assert should_run_now(
            datetime(2026, 1, 2, 23, 59, 30, tzinfo=schedule_mod.UTC8),
            "23:59",
            last_run_on=scheduler._last_run_on,
        )

    asyncio.run(scenario())
    assert calls == ["2026-01-01 23:59"]


def test_scheduler_does_not_backfill_when_enabled_after_the_sign_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """启用时签到点已过，今天不补签；第二天照常。

    直接把 _sign_once 跑一次，才算真的验证了「预置日期」这层保护：去掉
    start() 里的预置，这一轮就会立刻签到。
    """

    calls: list[bool] = []
    monkeypatch.setattr(
        schedule_mod,
        "_now",
        lambda: datetime(2026, 1, 1, 9, 0, tzinfo=schedule_mod.UTC8),
    )

    class _Plugin:
        def sign_settings(self):
            from types import SimpleNamespace

            return SimpleNamespace(enabled=True, time="08:00", notify=False)

        async def run_sign_in(self, force: bool = False, *, wait: bool = False):
            calls.append(wait)
            return []

    async def scenario() -> None:
        scheduler = SignScheduler(_Plugin())
        scheduler.start()
        assert scheduler._last_run_on == "2026-01-01"
        await scheduler._sign_once()
        await scheduler.stop()

    asyncio.run(scenario())
    assert calls == []
