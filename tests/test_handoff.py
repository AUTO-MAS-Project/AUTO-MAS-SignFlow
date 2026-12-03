#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of SignFlow.

#   SignFlow is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as published
#   by the Free Software Foundation, either version 3 of the License, or
#   (at your option) any later version.

#   SignFlow is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com
"""旧宿主签到开关交接：保留用户选择，避免重复签到与通知。"""

from __future__ import annotations

from types import SimpleNamespace

from signflow.config import SignFields, SignFlowConfig
from signflow.handoff import apply_host_handoff, host_handoff_payload


def _host(
    *,
    enabled: bool = True,
    notify: bool = True,
    run_on_startup: bool = False,
) -> SimpleNamespace:
    """模拟宿主 `ToolsConfig.GameSign` 的最小字段面。"""

    return SimpleNamespace(
        Enabled=enabled,
        NotifyEnabled=notify,
        RunOnStartup=run_on_startup,
    )


def _host_config(**kwargs) -> SimpleNamespace:
    """模拟宿主根配置：`ToolsConfig.GameSign` 下面才是开关。"""

    return SimpleNamespace(ToolsConfig=SimpleNamespace(GameSign=_host(**kwargs)))


def test_defaults_follow_host_switches() -> None:
    """插件仍是默认值时，签到、通知和启动触发都继承宿主旧值。"""

    payload = host_handoff_payload(
        _host(enabled=False, notify=False, run_on_startup=True),
        SignFields(),
    )

    assert payload["Sign"] == {
        "Enabled": False,
        "Notify": False,
        "RunOnStartup": True,
    }
    assert payload["Handoff"]["SwitchesApplied"] is True


def test_user_changed_switch_is_not_overwritten() -> None:
    """插件里已经改过的字段保留用户选择，只补尚未改动的字段。"""

    current = SignFields(Enabled=True, Notify=False, RunOnStartup=False)
    payload = host_handoff_payload(
        _host(enabled=False, notify=True, run_on_startup=True),
        current,
    )

    # Enabled 与默认值相同，沿用宿主 False；Notify 已由用户关闭，保持 False；
    # RunOnStartup 与默认值相同，沿用宿主 True。
    assert payload["Sign"] == {
        "Enabled": False,
        "RunOnStartup": True,
    }


def test_custom_time_does_not_block_switch_handoff() -> None:
    """只改签到时间不应阻止签到开关的交接。"""

    current = SignFields(Time="09:30")
    payload = host_handoff_payload(
        _host(enabled=False, notify=False, run_on_startup=False),
        current,
    )

    assert payload["Sign"] == {
        "Enabled": False,
        "Notify": False,
        "RunOnStartup": False,
    }


def test_apply_handoff_marks_only_once() -> None:
    """首次启用写入交接标记；再次启用不再覆盖用户后来改的值。"""

    import asyncio

    seen: list[SignFlowConfig] = []

    class _FakeConfig(SignFlowConfig):
        async def update(self, patch, *, check_visibility=True):
            seen.append(patch)
            self.Sign = patch.Sign
            self.Handoff = patch.Handoff

    plugin = SimpleNamespace(config=_FakeConfig())

    async def scenario() -> None:
        assert (
            await apply_host_handoff(
                plugin, config=_host_config(enabled=False, notify=False)
            )
            is True
        )
        assert (
            await apply_host_handoff(
                plugin, config=_host_config(enabled=True, notify=True)
            )
            is False
        )

    asyncio.run(scenario())

    assert len(seen) == 1
    assert plugin.config.Sign.Enabled is False
    assert plugin.config.Sign.Notify is False
    assert plugin.config.Handoff.SwitchesApplied is True
