#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of SignFlow.

#   SignFlow is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of the
#   License, or (at your option) any later version.

#   SignFlow is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com
"""能力清单：平台与操作来自注册表，账号与凭据一概不碰。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
import signflow
from signflow.accounts import CommunityFacade
from signflow.accounts_store import AccountsStore
from signflow.metadata import (
    FEATURE_SERVICES,
    READY,
    UNAVAILABLE,
    describe,
    feature_names,
    feature_services,
)
from signflow.platforms import PLATFORMS

_I18N = Path(signflow.__file__).resolve().parent / "i18n"
_LOCALES = ("zh-CN", "en-US", "ja-JP")


def _facade(tmp_path) -> CommunityFacade:
    """临时目录里的门面，避免用到真实账号文件。"""

    return CommunityFacade(store=AccountsStore(tmp_path / "accounts.json"))


def _platform_ids(payload: dict) -> list[str]:
    """清单里平台的排列顺序，页面按它渲染下拉框。"""

    return [item["platformId"] for item in payload["credentials"]]


def test_every_platform_lists_its_credential_field_and_label(tmp_path) -> None:
    """平台 id、凭据字段与词表键三者一一对应，页面据此取标签。"""

    payload = describe(_facade(tmp_path), {})

    assert _platform_ids(payload) == [spec.platform_id for spec in PLATFORMS]
    assert [item["field"] for item in payload["credentials"]] == [
        spec.token_field for spec in PLATFORMS
    ]
    assert all(
        item["labelKey"] == f"panel.platform.{item['platformId']}"
        for item in payload["credentials"]
    )


def test_targets_are_listed_per_platform(tmp_path) -> None:
    """一份凭据签多个目标时，清单里要把两个目标都写出来。"""

    payload = describe(_facade(tmp_path), {})
    by_id = {item["platformId"]: item for item in payload["credentials"]}

    assert [target["targetId"] for target in by_id["taygedo"]["targets"]] == [
        "taygedo",
        "cloud_yihuan",
    ]
    assert [target["labelKey"] for target in by_id["taygedo"]["targets"]] == [
        "panel.target.taygedo",
        "panel.target.cloud_yihuan",
    ]
    assert [target["targetId"] for target in by_id["kuro"]["targets"]] == ["kuro"]


def test_actions_come_from_plugin_registration(tmp_path) -> None:
    """可用操作由附属插件登记，没登记的平台一个字都不许编。"""

    facade = _facade(tmp_path)
    facade.register_platform_actions(
        "signflow.token", {"skland": ["refresh"], "kuro": ["sms_login"]}
    )

    payload = describe(facade, {})
    by_id = {item["platformId"]: item for item in payload["credentials"]}

    assert by_id["skland"]["actions"] == ["refresh"]
    assert by_id["kuro"]["actions"] == ["sms_login"]
    assert by_id["taygedo"]["actions"] == []


def test_missing_facade_still_lists_platforms() -> None:
    """门面取不到时平台清单照旧，只是所有操作都为空。"""

    payload = describe(None, {"notes": True})

    assert _platform_ids(payload) == [spec.platform_id for spec in PLATFORMS]
    assert all(item["actions"] == [] for item in payload["credentials"])


def test_features_mark_missing_companion_plugins(tmp_path) -> None:
    """附属插件没装只标成不可用，不该把整份清单打成错误。"""

    payload = describe(_facade(tmp_path), {"notes": False, "gacha": True})

    assert payload["features"] == {
        "notes": UNAVAILABLE,
        "gacha": READY,
        "token": UNAVAILABLE,
    }


def test_describe_never_reads_the_account_file(tmp_path, monkeypatch) -> None:
    """清单只回答「能做什么」，读账号文件是 /accounts 的事。"""

    def _boom(self):
        raise AssertionError("能力清单不该读账号文件")

    monkeypatch.setattr(AccountsStore, "load", _boom)

    assert describe(_facade(tmp_path), {})["credentials"]


@pytest.mark.parametrize("locale", _LOCALES)
def test_label_keys_exist_in_every_locale(locale: str) -> None:
    """清单给的是词表键，缺一条页面就会露出裸键。"""

    labels = json.loads((_I18N / f"{locale}.json").read_text(encoding="utf-8"))
    keys = [spec.label_key for spec in PLATFORMS]
    keys += [target.label_key for spec in PLATFORMS for target in spec.targets]

    assert [key for key in keys if f"plugins.signflow.{key}" not in labels] == []


def test_feature_names_and_services_line_up() -> None:
    """能力名与探测用的服务名按同一顺序排列。"""

    assert len(feature_names()) == len(feature_services()) == len(FEATURE_SERVICES)


class _Services:
    """只认识核心插件；其余服务名一律当作没装。"""

    def __init__(self, facade) -> None:
        self._facade = facade

    def require(self, name: str):
        """复现宿主服务总线的取用方式：返回可调用工厂，缺失抛 PluginError。"""

        from auto_mas_core import PluginError

        if name == "signflow.community":
            return lambda: self._facade
        raise PluginError(f"服务未注册: {name}")


def test_metadata_route_reports_ready_and_unavailable(monkeypatch, tmp_path) -> None:
    """走一遍端点：核心在、附属没装，清单仍然回 200。"""

    from auto_mas_core import Plugin
    from signflow.api import get_metadata

    monkeypatch.setattr(Plugin, "services", _Services(_facade(tmp_path)), raising=False)

    result = asyncio.run(get_metadata())

    assert result.code == 200
    assert result.features == {
        "notes": UNAVAILABLE,
        "gacha": UNAVAILABLE,
        "token": UNAVAILABLE,
    }
    assert [item["platformId"] for item in result.credentials] == [
        spec.platform_id for spec in PLATFORMS
    ]


def test_metadata_route_reports_missing_core(monkeypatch, tmp_path) -> None:
    """核心服务取不到时给出可读原因，而不是 500。"""

    from auto_mas_core import Plugin, PluginError
    from signflow.api import get_metadata

    class _Missing:
        def require(self, name: str):
            """任何服务都没有。"""

            raise PluginError(f"服务未注册: {name}")

    monkeypatch.setattr(Plugin, "services", _Missing(), raising=False)

    result = asyncio.run(get_metadata())

    assert result.code == 400
    assert result.message == "游戏社区核心插件未启用"
    assert result.credentials == []
