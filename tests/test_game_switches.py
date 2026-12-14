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
"""账号级游戏开关：清单与协议一致、默认开启、协议侧按开关过滤。"""

from __future__ import annotations

import asyncio

import pytest
from signflow.games import (
    GAME_CATALOG,
    effective_switches,
    enabled_game_ids,
    is_game_enabled,
    normalise_switches,
)
from signflow.protocols import kuro, miyoushe
from signflow.protocols.taygedo import _taygedo_community_ids_for_roles
from signflow.providers import _skland_app_code


def test_catalog_matches_protocol_game_ids() -> None:
    """展示清单不能和协议里的 game_biz / gameId 漂移。"""

    miyoushe_games = GAME_CATALOG["miyoushe"]
    assert [game.id for game in miyoushe_games] == list(miyoushe.GAME_CONFIG)
    # 展示名可以比协议名更完整（如补上「崩坏：」前缀），但别名不能为空。
    assert all(game.name for game in miyoushe_games)
    assert miyoushe_games[-1].name == "星布谷地"

    kuro_games = GAME_CATALOG["kuro"]
    assert [game.id for game in kuro_games] == list(kuro.GAME_CONFIG)
    assert [game.name for game in kuro_games] == [
        config["name"] for config in kuro.GAME_CONFIG.values()
    ]

    taygedo_games = GAME_CATALOG["taygedo"]
    assert [game.id for game in taygedo_games] == ["1256", "1289", "cloud"]
    assert taygedo_games[-1].name == "云异环"

    assert [game.id for game in GAME_CATALOG["skland"]] == [
        "arknights",
        "endfield",
    ]
    assert GAME_CATALOG["cloud_genshin"][0].id == "genshin"


def test_missing_switches_default_to_enabled() -> None:
    """老账号没有开关字段，或新游戏首次出现时，都应默认继续签到。"""

    assert is_game_enabled(None, "miyoushe", "hk4e_cn") is True
    assert is_game_enabled({}, "miyoushe", "hk4e_cn") is True
    assert is_game_enabled({"miyoushe:nap_cn": False}, "miyoushe", "hk4e_cn") is True
    assert is_game_enabled({"miyoushe:nap_cn": False}, "miyoushe", "nap_cn") is False


def test_effective_switches_contains_every_known_game() -> None:
    """前端拿到的是完整映射，不需要自己猜默认值。"""

    switches = effective_switches({"miyoushe:nap_cn": False})

    assert switches["miyoushe:nap_cn"] is False
    assert switches["miyoushe:hk4e_cn"] is True
    assert switches["kuro:3"] is True
    assert len(switches) == sum(len(games) for games in GAME_CATALOG.values())


def test_enabled_game_ids_filters_only_that_platform() -> None:
    switches = {
        "miyoushe:nap_cn": False,
        "miyoushe:hk4e_cn": False,
        "kuro:2": False,
    }

    assert enabled_game_ids(switches, "miyoushe") == frozenset(
        {"hkrpg_cn", "bh2_cn", "bh3_cn", "nxx_cn", "hyg_cn"}
    )
    assert enabled_game_ids(switches, "kuro") == frozenset({"3"})
    assert enabled_game_ids(switches, "taygedo") == frozenset({"1256", "1289", "cloud"})


def test_normalise_switches_rejects_unknown_keys() -> None:
    assert normalise_switches({"miyoushe:nap_cn": False}) == {"miyoushe:nap_cn": False}
    with pytest.raises(ValueError, match="未知签到游戏"):
        normalise_switches({"miyoushe:not-a-game": False})


def test_miyoushe_role_filter_uses_game_biz() -> None:
    roles = [
        {"game_biz": "hk4e_cn", "game_uid": "1"},
        {"game_biz": "nap_cn", "game_uid": "2"},
    ]

    assert miyoushe._filter_enabled_roles(roles, frozenset({"nap_cn"})) == [roles[1]]
    assert miyoushe._filter_enabled_roles(roles, None) == roles


def test_kuro_empty_token_only_reports_enabled_games() -> None:
    results = asyncio.run(kuro.kuro_sign_in("", enabled_games=frozenset({"3"})))

    assert [item["game"] for item in results] == ["鸣潮"]
    assert asyncio.run(kuro.kuro_sign_in("", enabled_games=frozenset())) == []


def test_skland_app_code_follows_enabled_games() -> None:
    assert _skland_app_code(None) == "all"
    assert _skland_app_code(frozenset({"arknights", "endfield"})) == "all"
    assert _skland_app_code(frozenset({"arknights"})) == "arknights"
    assert _skland_app_code(frozenset({"endfield"})) == "endfield"


def test_taygedo_community_filter_uses_role_game_ids() -> None:
    roles = [{"gameId": "1256"}, {"gameId": "1289"}]

    assert _taygedo_community_ids_for_roles(roles) == ("1", "2")
    assert _taygedo_community_ids_for_roles(
        roles, enabled_games=frozenset({"1289"})
    ) == ("2",)
