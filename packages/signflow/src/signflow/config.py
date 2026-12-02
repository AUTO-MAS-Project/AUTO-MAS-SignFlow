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

from auto_mas_core import ConfigGroup, PluginConfig
from pydantic import Field


class CacheFields(ConfigGroup):
    """社区数据缓存策略。"""

    ActivityTtlSeconds: int = Field(
        default=180,
        ge=30,
        le=3600,
        description="日常便笺缓存有效期（秒）",
    )


class SignFields(ConfigGroup):
    """每日社区签到的调度设置。

    三个开关的默认值刻意与宿主旧版 `ToolsConfig.GameSign` 保持一致（全部
    关闭）：插件装到一台从没开过自动签到的机器上时，启用插件不该顺手把
    每天 08:00 的签到和通知打开。用户真要用，由 `on_enable` 把宿主旧开关
    搬过来，或者自己在插件设置里打开。
    """

    Enabled: bool = Field(
        default=False,
        description="启用每日自动签到",
    )
    Time: str = Field(
        default="08:00",
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$",
        description="每日签到时间（HH:MM）",
    )
    Notify: bool = Field(
        default=False,
        description="签到完成后发送通知",
    )
    RunOnStartup: bool = Field(
        default=False,
        description="插件启用后立即签到一次",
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
