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
"""插件能力清单：页面据此渲染平台、目标与可用操作。

页面不该认识任何平台名。平台有几个、每个平台用哪个凭据字段、能签哪些目标、
现在能做什么操作，全部来自这份清单。清单只读静态注册表与插件的操作登记，
不读账号文件、不访问上游，也不带任何凭据内容——它回答「能做什么」，
账号接口回答「已经配了什么」，两者分开。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, TypedDict

from .accounts import CommunityFacade
from .platforms import PLATFORMS, PlatformSpec

__all__ = [
    "FEATURE_SERVICES",
    "READY",
    "UNAVAILABLE",
    "FeatureState",
    "MetadataPayload",
    "describe",
    "feature_names",
    "feature_services",
]

READY = "ready"
UNAVAILABLE = "unavailable"

# 清单里每个附属能力只有这两种取值，页面按它决定入口是否可点。
FeatureState = Literal["ready", "unavailable"]

# 附属插件没装属于正常状态（用户按需安装），清单里如实标注，页面据此隐藏入口。
FEATURE_SERVICES: tuple[tuple[str, str], ...] = (
    ("notes", "signflow.notes"),
    ("gacha", "signflow.gacha.games"),
    ("token", "signflow.token"),
)


def feature_names() -> tuple[str, ...]:
    """返回清单里会出现的附属能力名。"""

    return tuple(name for name, _ in FEATURE_SERVICES)


def feature_services() -> tuple[str, ...]:
    """返回探测可用性要问的服务名，与 `feature_names()` 一一对应。"""

    return tuple(service for _, service in FEATURE_SERVICES)


def _credential(spec: PlatformSpec, actions: tuple[str, ...]) -> dict[str, object]:
    """把一个平台压成页面要的几行：凭据字段、词表键、目标与当前可用操作。"""

    return {
        "platformId": spec.platform_id,
        "field": spec.token_field,
        "labelKey": spec.label_key,
        "targets": [
            {"targetId": target.target_id, "labelKey": target.label_key}
            for target in spec.targets
        ],
        "actions": list(actions),
    }


class MetadataPayload(TypedDict):
    """`describe()` 的返回形状。

    端点按字段名逐项取用，不走 `**payload` 展开：给这份字典改名时，类型检查
    和调用点会一起报错，而不是等某个请求进来才 500。
    """

    credentials: list[dict[str, object]]
    features: dict[str, FeatureState]


def describe(
    facade: CommunityFacade | None, available: Mapping[str, bool]
) -> MetadataPayload:
    """拼出能力清单。

    `facade` 只用来问「哪个平台现在能做什么」，取不到时平台与目标照旧列出，
    只是操作都为空——清单本身不该因为某个附属插件没就绪而整页失效。
    """

    credentials = []
    for spec in PLATFORMS:
        actions = facade.actions_for(spec.platform_id) if facade is not None else ()
        credentials.append(_credential(spec, actions))
    return {
        "credentials": credentials,
        "features": {
            name: READY if available.get(name) else UNAVAILABLE
            for name, _ in FEATURE_SERVICES
        },
    }
