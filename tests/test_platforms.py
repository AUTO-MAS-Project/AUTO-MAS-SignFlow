#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of SignFlow.

#   SignFlow is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of the
#   License, or (at your option) any later version.

#   SignFlow is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com
"""平台注册表：平台 id、签到目标与运行时操作登记的契约。"""

from __future__ import annotations

import pytest
from signflow import providers
from signflow.accounts import CommunityFacade
from signflow.accounts_store import AccountsStore
from signflow.platforms import (
    PLATFORMS,
    PLATFORMS_BY_ID,
    platform_for_token_field,
    resolve_platform_id,
)


def _facade(tmp_path) -> CommunityFacade:
    """建一个不碰真实数据目录的门面。"""

    return CommunityFacade(store=AccountsStore(tmp_path / "accounts.json"))


def test_registry_mirrors_every_provider() -> None:
    """注册表必须与 PROVIDERS 一一对应、顺序一致：漏一个等于少一个平台。"""

    assert [spec.token_field for spec in PLATFORMS] == [
        provider.token_field for provider in providers.PROVIDERS
    ]
    assert [spec.platform_id for spec in PLATFORMS] == [
        provider.platform_id for provider in providers.PROVIDERS
    ]


def test_platform_ids_are_unique_and_stable() -> None:
    """平台 id 是接口与词表的键，重复会让页面贴错标签、刷新刷错平台。"""

    ids = [spec.platform_id for spec in PLATFORMS]
    assert ids == ["skland", "miyoushe", "cloud_genshin", "kuro", "taygedo"]
    assert len(ids) == len(set(ids))
    assert set(PLATFORMS_BY_ID) == set(ids)


def test_labels_are_translation_keys_only() -> None:
    """下发的只有词表键，任何一门语言的文案都不该出现在注册表里。"""

    for spec in PLATFORMS:
        assert spec.label_key == f"panel.platform.{spec.platform_id}"
        for target in spec.targets:
            assert target.label_key == f"panel.target.{target.target_id}"


def test_taygedo_credential_signs_two_targets() -> None:
    """塔吉多一份凭据签塔吉多与云异环：平台与签到目标必须能一对多。"""

    spec = PLATFORMS_BY_ID["taygedo"]

    assert [target.target_id for target in spec.targets] == [
        "taygedo",
        "cloud_yihuan",
    ]


def test_other_platforms_sign_a_single_target() -> None:
    """一凭据一目标的平台，目标 id 与平台 id 同名。"""

    for platform_id in ("skland", "miyoushe", "cloud_genshin", "kuro"):
        spec = PLATFORMS_BY_ID[platform_id]
        assert [target.target_id for target in spec.targets] == [platform_id]


def test_target_lookup_ignores_unknown_ids() -> None:
    """查不到的目标返回 None，调用方自己决定怎么退化。"""

    spec = PLATFORMS_BY_ID["taygedo"]

    assert spec.target("cloud_yihuan") is not None
    assert spec.target("skland") is None


def test_resolve_accepts_id_and_legacy_display_name() -> None:
    """便笺插件仍按活动定义里的中文名取凭据，旧写法必须继续可用。"""

    assert resolve_platform_id("skland") == "skland"
    assert resolve_platform_id("森空岛") == "skland"
    assert resolve_platform_id(" 库街区 ") == "kuro"


def test_resolve_rejects_unknown_platform() -> None:
    """写错平台名要立刻报错，静默兜底只会让人对着空白页面猜。"""

    with pytest.raises(ValueError, match="未知社区平台"):
        resolve_platform_id("bilibili")


def test_token_field_lookup_tolerates_unknown_field() -> None:
    """宿主多出一个凭据字段时返回 None：少列一行，不要整页 500。"""

    spec = platform_for_token_field("SklandToken")

    assert spec is not None
    assert spec.platform_id == "skland"
    assert platform_for_token_field("UnknownToken") is None


def test_registered_actions_merge_across_plugins(tmp_path) -> None:
    """刷新与短信登录可能分属两个插件，页面拿到的应是平台的全集。"""

    facade = _facade(tmp_path)

    facade.register_platform_actions("signflow.token", {"skland": ["refresh"]})
    facade.register_platform_actions(
        "signflow.login", {"skland": ["sms_login", "refresh"], "kuro": ["sms_login"]}
    )

    assert facade.platform_actions() == {
        "skland": ("refresh", "sms_login"),
        "kuro": ("sms_login",),
    }
    assert facade.actions_for("森空岛") == ("refresh", "sms_login")

    facade.unregister_platform_actions("signflow.login")

    assert facade.actions_for("skland") == ("refresh",)
    assert facade.actions_for("kuro") == ()


def test_re_enabling_replaces_instead_of_stacking(tmp_path) -> None:
    """重复启用同一个插件不能让按钮翻倍，登记按插件名覆盖。"""

    facade = _facade(tmp_path)

    facade.register_platform_actions("signflow.token", {"skland": ["refresh"]})
    facade.register_platform_actions("signflow.token", {"kuro": ["sms_login"]})

    assert facade.platform_actions() == {"kuro": ("sms_login",)}


def test_registration_requires_an_owner(tmp_path) -> None:
    """没有插件名的登记无法撤销，直接拒绝。"""

    facade = _facade(tmp_path)

    with pytest.raises(ValueError, match="必须给出插件名"):
        facade.register_platform_actions("  ", {"skland": ["refresh"]})


def test_facade_token_field_accepts_both_spellings(tmp_path) -> None:
    """凭据字段查找对新旧两种写法给出同一个答案。"""

    facade = _facade(tmp_path)

    assert facade.token_field("skland") == "SklandToken"
    assert facade.token_field("森空岛") == "SklandToken"
