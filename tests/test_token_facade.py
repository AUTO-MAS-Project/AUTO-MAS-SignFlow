#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of SignFlow.

#   SignFlow is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.

#   SignFlow is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com
"""Token 门面：凭据状态盘点与刷新写回，逐条覆盖每一种回话。"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

import pytest
from auto_mas_core import Plugin
from signflow.platforms import PLATFORMS, PlatformSpec
from signflow_token import credentials
from signflow_token.credentials import TokenFacade


@dataclass
class _Account:
    """账号门面的账号投影：uid、名字、启用状态与凭据映射。"""

    uid: str
    name: str = "主号"
    enabled: bool = True
    tokens: dict[str, str] = field(default_factory=dict)


class _Community:
    """核心插件账号门面的替身：只实现 Token 用到的几个方法。"""

    def __init__(self, accounts: list[_Account], specs=None) -> None:
        self._accounts = accounts
        self._specs = tuple(specs) if specs is not None else PLATFORMS
        self.persisted: list[tuple[str, str, str]] = []
        self.actions: dict[str, tuple[str, ...]] = {}

    def platform_specs(self):
        """平台注册表：字段名、平台 id 与词表键都由它给。"""

        return self._specs

    def platforms(self):
        """凭据字段名与平台显示名的对照（老调用方仍在用）。"""

        return tuple((spec.token_field, spec.display_name) for spec in self._specs)

    def token_fields(self):
        """宿主注册表里的凭据字段顺序。"""

        return tuple(spec.token_field for spec in self._specs)

    def register_platform_actions(self, owner: str, actions) -> None:
        """登记插件能提供的平台操作；这里只记下来供断言。"""

        assert owner == "signflow.token"
        for platform, items in actions.items():
            self.actions[platform] = tuple(items)

    def unregister_platform_actions(self, owner: str) -> None:
        """插件停用时撤回登记。"""

        assert owner == "signflow.token"
        self.actions.clear()

    def accounts(self):
        """全部账号组。"""

        return tuple(self._accounts)

    def account(self, account_uid: str) -> _Account | None:
        """按 UID 取账号；None 表示账号组不存在。"""

        return next((item for item in self._accounts if item.uid == account_uid), None)

    def proxy(self) -> str:
        """宿主代理设置；测试里留空，不真的走网络。"""

        return ""

    async def save_credential(
        self,
        account_uid: str,
        field: str,
        value: str,
        *,
        expected: str | None = None,
    ) -> None:
        """核心插件的凭据写回；记下来供断言使用。"""

        self.persisted.append((account_uid, field, value))


class _Registry:
    """宿主服务表的替身：require 返回「调用后得到门面」的方法。"""

    def __init__(self, community: _Community) -> None:
        self._community = community

    def require(self, name: str):
        """只认核心插件账号服务，其余服务名视为缺陷。"""

        assert name == "signflow.community"
        return lambda: self._community


def _patch(monkeypatch, community: _Community) -> None:
    """把宿主服务表换成替身，避免真的去读账号配置。"""

    monkeypatch.setattr(Plugin, "services", _Registry(community), raising=False)


def test_status_lists_every_registered_field(monkeypatch) -> None:
    """每个账号都按宿主注册表列全部凭据字段，空字段明确标成未配置。"""

    _patch(monkeypatch, _Community([_Account("a")]))

    row = TokenFacade().status()[0]

    assert [item["field"] for item in row["items"]] == [
        spec.token_field for spec in PLATFORMS
    ]
    assert all(item["configured"] is False for item in row["items"])
    # 云原神的旧字段留空是常态（米游社凭据已经覆盖），文案要跟其它平台区分开。
    assert [item["legacy"] for item in row["items"]] == [
        spec.legacy for spec in PLATFORMS
    ]
    assert [item["message"] for item in row["items"] if not item["legacy"]] == [
        "尚未配置"
    ] * len([spec for spec in PLATFORMS if not spec.legacy])
    assert "米游社凭据已覆盖" in str(row["items"][2]["message"])


def test_status_filters_by_account_ids(monkeypatch) -> None:
    """传入账号列表时只返回这些账号；空列表退化为全量。"""

    community = _Community([_Account("a"), _Account("b")])
    _patch(monkeypatch, community)

    facade = TokenFacade()

    assert [row["uid"] for row in facade.status(["b"])] == ["b"]
    assert len(facade.status([])) == 2


def test_status_reports_invalid_credential(monkeypatch) -> None:
    """格式不合法的凭据标成无效，并把宿主的原因原样带出来。"""

    account = _Account("a", tokens={"SklandToken": '{"cred":"only-cred"}'})
    _patch(monkeypatch, _Community([account]))

    item = TokenFacade().status()[0]["items"][0]

    assert item["field"] == "SklandToken"
    assert item["configured"] is True
    assert item["checked"] is True
    assert item["valid"] is False
    assert "必须同时包含" in str(item["message"])


def test_status_marks_unregistered_platform_as_unchecked(monkeypatch) -> None:
    """宿主新增平台但本插件还没接通校验时，如实说没校验，不伪装成通过。"""

    community = _Community(
        [_Account("a", tokens={"NewToken": "x"})],
        specs=[
            PlatformSpec(
                platform_id="new_platform",
                token_field="NewToken",
                display_name="新平台",
                label_key="panel.platform.new_platform",
                targets=(),
            )
        ],
    )
    _patch(monkeypatch, community)

    item = TokenFacade().status()[0]["items"][0]

    assert item["configured"] is True
    assert item["checked"] is False
    assert item["valid"] is False
    assert item["message"] == "该平台暂不支持本地校验"


def test_refresh_rejects_missing_account(monkeypatch) -> None:
    """账号组不存在时提示去选一个，而不是抛 KeyError。"""

    _patch(monkeypatch, _Community([]))

    with pytest.raises(ValueError, match="已保存的社区账号"):
        asyncio.run(TokenFacade().refresh("missing"))


def test_refresh_rejects_account_without_credentials(monkeypatch) -> None:
    """账号在但一个凭据都没配时，直接说没得刷新。"""

    _patch(monkeypatch, _Community([_Account("a")]))

    with pytest.raises(ValueError, match="还没有可刷新的凭据"):
        asyncio.run(TokenFacade().refresh("a"))


def test_refresh_writes_back_updated_credential(monkeypatch) -> None:
    """刷新出新值时写回账号组，并如实报告已更新。"""

    account = _Account("a", tokens={"SklandToken": "old"})
    community = _Community([account])
    _patch(monkeypatch, community)

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        assert spec is not None
        assert spec.platform_id == "skland"
        assert proxy == ""
        return "new"

    persisted: list[tuple[str, str, str]] = []

    async def fake_persist(
        account_uid: str, field: str, raw: str, *, expected: str | None = None
    ) -> None:
        persisted.append((account_uid, field, raw))

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)
    monkeypatch.setattr(credentials, "_persist", fake_persist)

    result = asyncio.run(TokenFacade().refresh("a"))

    assert result["uid"] == "a"
    assert persisted == [("a", "SklandToken", "new")]
    assert result["items"] == [
        {
            "field": "SklandToken",
            "platformId": "skland",
            "platform": "森空岛",
            "labelKey": "panel.platform.skland",
            "legacy": False,
            "refreshed": True,
            "message": "凭据已更新",
        }
    ]


def test_refresh_keeps_going_after_one_platform_fails(monkeypatch) -> None:
    """单个平台失败不影响其它平台，失败项单独带上原因。"""

    account = _Account("a", tokens={"SklandToken": "old", "TaygedoToken": "旧"})
    _patch(monkeypatch, _Community([account]))

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        if spec is not None and spec.platform_id == "skland":
            raise ValueError("森空岛凭据刷新失败: 上游拒绝请求")
        return "新"

    persisted: list[tuple[str, str, str]] = []

    async def fake_persist(
        account_uid: str, field: str, raw: str, *, expected: str | None = None
    ) -> None:
        persisted.append((account_uid, field, raw))

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)
    monkeypatch.setattr(credentials, "_persist", fake_persist)

    items = asyncio.run(TokenFacade().refresh("a"))["items"]

    assert [item["refreshed"] for item in items] == [False, True]
    assert "上游拒绝请求" in str(items[0]["message"])
    assert persisted == [("a", "TaygedoToken", "新")]


def test_refresh_skips_platforms_without_a_refresh_endpoint(monkeypatch) -> None:
    """云原神没有刷新端点，刷新全部时跳过它，而不是整单失败。"""

    account = _Account("a", tokens={"SklandToken": "old", "CloudGenshinToken": "旧"})
    _patch(monkeypatch, _Community([account]))

    refreshed: list[str] = []

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        assert spec is not None
        refreshed.append(spec.platform_id)
        return "new"

    async def fake_persist(
        account_uid: str, field: str, raw: str, *, expected: str | None = None
    ) -> None:
        return None

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)
    monkeypatch.setattr(credentials, "_persist", fake_persist)

    items = asyncio.run(TokenFacade().refresh("a"))["items"]

    assert refreshed == ["skland"]
    assert [item["field"] for item in items] == ["SklandToken"]


def test_refresh_reports_when_no_credential_supports_refresh(monkeypatch) -> None:
    """只配了云原神旧字段时要说「暂不支持刷新」，不能说成「还没配凭据」。"""

    account = _Account("a", tokens={"CloudGenshinToken": "旧"})
    _patch(monkeypatch, _Community([account]))

    with pytest.raises(ValueError, match="暂不支持自动刷新"):
        asyncio.run(TokenFacade().refresh("a"))


def test_register_actions_failure_does_not_break_plugin_enable(
    monkeypatch, caplog
) -> None:
    """登记失败只该少几个按钮，不该让整个 Token 插件启用不了。"""

    class _Broken(_Community):
        def register_platform_actions(self, owner: str, actions) -> None:
            raise RuntimeError("门面不在")

    _patch(monkeypatch, _Broken([_Account("a")]))

    with caplog.at_level(logging.WARNING):
        credentials.register_actions()

    assert "登记平台操作失败" in caplog.text


def test_refresh_skips_persist_when_value_unchanged(monkeypatch) -> None:
    """上游回同一个值时不必写盘，如实说凭据仍然有效。"""

    account = _Account("a", tokens={"SklandToken": "same"})
    _patch(monkeypatch, _Community([account]))

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        return "same"

    async def fake_persist(
        account_uid: str, field: str, raw: str, *, expected: str | None = None
    ) -> None:
        raise AssertionError("值没变时不应写回")

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)
    monkeypatch.setattr(credentials, "_persist", fake_persist)

    item = asyncio.run(TokenFacade().refresh("a"))["items"][0]

    assert item["refreshed"] is True
    assert item["message"] == "凭据仍然有效"


def test_refresh_reports_persist_failure(monkeypatch) -> None:
    """写回失败不能说成成功：上游可能已消费旧凭据。"""

    account = _Account("a", tokens={"SklandToken": "old"})
    _patch(monkeypatch, _Community([account]))

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        return "new"

    async def fake_persist(
        account_uid: str, field: str, raw: str, *, expected: str | None = None
    ) -> None:
        raise OSError("磁盘只读")

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)
    monkeypatch.setattr(credentials, "_persist", fake_persist)

    item = asyncio.run(TokenFacade().refresh("a"))["items"][0]

    assert item["refreshed"] is False
    assert item["message"] == "刷新成功但写回失败，请重试"


def test_refresh_only_touches_requested_fields(monkeypatch) -> None:
    """指定字段时只刷新这些字段，没配的字段跳过而不是报错。"""

    account = _Account("a", tokens={"SklandToken": "old", "TaygedoToken": "旧"})
    _patch(monkeypatch, _Community([account]))

    seen: list[str] = []

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        assert spec is not None
        seen.append(spec.platform_id)
        return f"{raw}-new"

    async def fake_persist(
        account_uid: str, field: str, raw: str, *, expected: str | None = None
    ) -> None:
        return None

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)
    monkeypatch.setattr(credentials, "_persist", fake_persist)

    asyncio.run(TokenFacade().refresh("a", ["SklandToken", "KuroToken"]))

    assert seen == ["skland"]


def test_persist_writes_through_core_plugin_account_store(monkeypatch) -> None:
    """凭据刷新必须写进核心插件的账号库；宿主配置早已没有社区账号字段。"""

    community = _Community([_Account("a")])
    _patch(monkeypatch, community)

    asyncio.run(credentials._persist("a", "TaygedoToken", "rotated"))

    assert community.persisted == [("a", "TaygedoToken", "rotated")]


def test_refresh_does_not_overwrite_edit_made_while_waiting(
    tmp_path, monkeypatch
) -> None:
    """刷新等上游时用户改了凭据：迟到的结果不能把用户的新值盖回去。

    回归对应用户在账号页清空/替换字段后，旧刷新请求才返回的场景。
    """

    from signflow.accounts import CommunityFacade
    from signflow.accounts_store import AccountsStore

    facade = CommunityFacade(store=AccountsStore(tmp_path / "accounts.json"))
    account = facade.create_account("主号")
    facade.update_account(account.uid, tokens={"SklandToken": "old"})
    _patch(monkeypatch, facade)

    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_refresh(
        spec: PlatformSpec | None, raw: str, proxy: str | None
    ) -> str:
        started.set()
        await release.wait()
        return "new"

    monkeypatch.setattr(credentials, "_refresh_one", fake_refresh)

    async def scenario():
        task = asyncio.create_task(TokenFacade().refresh(account.uid))
        await started.wait()
        # 用户在等待期间换成自己的新凭据。
        facade.update_account(account.uid, tokens={"SklandToken": "user-new"})
        release.set()
        return await task

    item = asyncio.run(scenario())["items"][0]

    assert item["refreshed"] is False
    assert "保留新值" in str(item["message"])
    assert facade.account(account.uid).tokens["SklandToken"] == "user-new"


def test_register_actions_declares_platform_capabilities(monkeypatch) -> None:
    """启用时把接通的平台操作登记到核心门面，停用时整批撤回。"""

    community = _Community([_Account("a")])
    _patch(monkeypatch, community)

    credentials.register_actions()

    assert community.actions == {
        "skland": ("refresh",),
        "miyoushe": ("refresh",),
        "taygedo": ("refresh",),
        "kuro": ("sms_login",),
    }

    credentials.unregister_actions()

    assert community.actions == {}
