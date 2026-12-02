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

"""SignFlow 核心插件自有配置。"""

from __future__ import annotations

from typing import Annotated

from auto_mas_core import ConfigGroup, PluginConfig, UiVisibility, ui
from pydantic import Field


class CacheFields(ConfigGroup):
    """社区数据缓存策略。"""

    ActivityTtlSeconds: int = Field(
        default=180,
        ge=30,
        le=3600,
        description="减少重复请求、加快页面响应、降低风控概率、账号变更自动失效",
    )


class SignFields(ConfigGroup):
    """每日社区签到的调度设置。"""

    Enabled: bool = Field(
        default=True,
        description="启用每日自动签到",
    )
    MiyousheCoin: bool = Field(
        default=True,
        description="签到米游币（米游社每日任务）",
    )
    Time: str = Field(
        default="08:00",
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$",
        description="每日签到时间（HH:MM）",
    )
    Notify: bool = Field(
        default=True,
        description="签到完成后发送通知",
    )
    RunOnStartup: bool = Field(
        default=False,
        description="应用启动并启用插件后立即执行一次签到",
    )


class HandoffFields(ConfigGroup):
    """从旧宿主接管时的一次性交接状态。

    这些标记只用于避免重复搬运，不属于用户可编辑的业务设置；隐藏处理，
    但仍随插件配置持久化，停用再启用不会重新覆盖用户已经做过的选择。
    """

    SwitchesApplied: bool = Field(
        default=False,
        description="旧宿主签到与通知开关是否已交接",
    )


class SignFlowConfig(PluginConfig):
    """SignFlow 核心插件的持久化配置。"""

    # 便笺缓存由 signflow-notes 持有，有效期却属于核心插件的配置面：用户要能在
    # 插件设置里直接改，所以这组不隐藏，取值由门面转交给便笺插件。
    Cache: CacheFields = Field(
        default_factory=CacheFields,
        description="社区数据缓存策略",
    )
    Sign: SignFields = Field(
        default_factory=SignFields,
        description="每日签到调度",
    )
    Handoff: Annotated[HandoffFields, ui(visibility=UiVisibility.HIDE)] = Field(
        default_factory=HandoffFields,
        description="旧宿主配置接管状态",
    )
