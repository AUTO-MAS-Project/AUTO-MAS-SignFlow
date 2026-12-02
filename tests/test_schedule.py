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
from signflow.schedule import (
    SignScheduler,
    format_report,
    parse_sign_time,
    seconds_until_next_run,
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

    async def run_sign_in(self, force: bool = False):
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
