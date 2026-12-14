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

"""各社区可单独开关的签到游戏清单。

账号文件只存「平台:游戏」形式的布尔开关，键名必须稳定：平台 ID 与游戏 ID
都来自协议侧已经使用的标识（米游社的 game_biz、库街区的 gameId 等），不把
显示名写进存储层。缺失的键按开启处理，因此新增游戏不会让老账号突然失去签到。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

__all__ = [
    "GAME_CATALOG",
    "GameOption",
    "all_switch_keys",
    "effective_switches",
    "enabled_game_ids",
    "is_game_enabled",
    "normalise_switches",
    "switch_key",
]


@dataclass(frozen=True)
class GameOption:
    """一个可签到的游戏：`id` 用于存储与协议过滤，`name` 只用于展示。"""

    id: str
    name: str


# 顺序与 `providers.PROVIDERS` 一致；同一个社区下的游戏按用户最常签到的顺序排列。
GAME_CATALOG: dict[str, tuple[GameOption, ...]] = {
    "skland": (
        GameOption("arknights", "明日方舟"),
        GameOption("endfield", "明日方舟：终末地"),
    ),
    "miyoushe": (
        GameOption("hk4e_cn", "原神"),
        GameOption("hkrpg_cn", "崩坏：星穹铁道"),
        GameOption("nap_cn", "绝区零"),
        GameOption("bh2_cn", "崩坏学园2"),
        GameOption("bh3_cn", "崩坏3"),
        GameOption("nxx_cn", "未定事件簿"),
        GameOption("hyg_cn", "星布谷地"),
    ),
    "cloud_genshin": (GameOption("genshin", "原神·云游戏"),),
    "taygedo": (
        GameOption("1256", "幻塔"),
        GameOption("1289", "异环"),
        GameOption("cloud", "云异环"),
    ),
    "kuro": (
        GameOption("2", "战双帕弥什"),
        GameOption("3", "鸣潮"),
    ),
}


def switch_key(platform_id: str, game_id: str) -> str:
    """返回存储用的稳定键，例如 `miyoushe:nap_cn`。"""

    return f"{platform_id}:{game_id}"


def all_switch_keys() -> tuple[str, ...]:
    """按清单顺序返回全部已知开关键。"""

    return tuple(
        switch_key(platform_id, game.id)
        for platform_id, games in GAME_CATALOG.items()
        for game in games
    )


def is_game_enabled(
    switches: Mapping[str, bool] | None,
    platform_id: str,
    game_id: str,
) -> bool:
    """判断某游戏是否开启；未记录过的键默认开启。"""

    if switches is None:
        return True
    return bool(switches.get(switch_key(platform_id, game_id), True))


def enabled_game_ids(
    switches: Mapping[str, bool] | None,
    platform_id: str,
) -> frozenset[str]:
    """返回某社区当前开启的游戏 ID 集合。"""

    return frozenset(
        game.id
        for game in GAME_CATALOG.get(platform_id, ())
        if is_game_enabled(switches, platform_id, game.id)
    )


def effective_switches(switches: Mapping[str, bool] | None) -> dict[str, bool]:
    """把只存了差异的开关展开成完整映射，供前端直接渲染。"""

    return {
        switch_key(platform_id, game.id): is_game_enabled(
            switches,
            platform_id,
            game.id,
        )
        for platform_id, games in GAME_CATALOG.items()
        for game in games
    }


def normalise_switches(raw: Mapping[str, object]) -> dict[str, bool]:
    """校验前端提交的开关键；拼错或来自旧版本时明确报错而不是静默丢弃。"""

    known = set(all_switch_keys())
    unknown = sorted(str(key) for key in raw if str(key) not in known)
    if unknown:
        raise ValueError(f"未知签到游戏：{', '.join(unknown)}")
    return {str(key): bool(value) for key, value in raw.items()}
