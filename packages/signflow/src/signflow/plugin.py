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

"""SignFlow 核心插件实例。"""

from __future__ import annotations

from types import SimpleNamespace

from auto_mas_core import ExtensionPlugin
from fastapi import APIRouter

from .accounts import CommunityFacade
from .api import router as community_router
from .config import SignFlowConfig
from .reports import ReportStore
from .schedule import SignScheduler
from .sign import SignFacade


class Plugin(ExtensionPlugin):
    """游戏社区核心插件。

    核心插件承担签到主功能：账号、凭据与平台协议门面，签到编排也在这里。
    便笺采集在 `signflow-notes` 附属插件，本插件不再转发宿主便笺实现。
    """

    config_class = SignFlowConfig

    # 附属插件不自己开 HTTP 端点：宿主只认插件自有前缀，前端也只需要记住
    # 一个 /api/plugin/signflow。便笺等查询能力由本插件代发，插件被停用时
    # 仍能返回一条用户看得懂的失败原因。
    api_router = APIRouter()
    api_router.include_router(community_router)

    # 附属插件（便笺 / 抽卡 / Token）以服务名依赖本插件，未启用时无法启用。
    # 一个能力一个服务名：附属插件只声明自己真正要用的那一个，接口面越小越不容易被误用。
    provides_services = {
        "signflow.community": "community",
        "signflow.sign": "run_sign_in",
    }

    def __init__(self, config=None, record=None):
        """初始化核心插件，预先持有唯一的账号门面与签到门面实例。"""

        super().__init__(config=config, record=record)
        self._facade = CommunityFacade(self._note_cache_ttl)
        self._sign = SignFacade(
            self._facade,
            # 设置页已移除「签到米游币」开关，米游币签到固定启用。
            coin_enabled=lambda: True,
        )
        self._reports = ReportStore()
        self._scheduler = SignScheduler(self)

    def sign_settings(self) -> SimpleNamespace:
        """返回签到调度设置；无配置时视为关闭，避免测试或预览环境自动跑签到。"""

        settings = getattr(self.config, "Sign", None)
        if settings is None:
            return SimpleNamespace(
                enabled=False, time="08:00", notify=False, run_on_startup=False
            )
        return SimpleNamespace(
            enabled=settings.Enabled,
            time=settings.Time,
            notify=settings.Notify,
            run_on_startup=bool(getattr(settings, "RunOnStartup", False)),
        )

    def _note_cache_ttl(self) -> float:
        """读取便笺缓存有效期（秒），未配置时默认 240 秒。

        便笺缓存由 `signflow-notes` 持有，缓存策略属于内部配置；设置页已
        移除该项，核心仍按配置值经门面转交，保证旧配置可兼容读取。
        """

        cache = getattr(self.config, "Cache", None)
        return float(getattr(cache, "ActivityTtlSeconds", 240))

    def community(self) -> CommunityFacade:
        """返回社区账号与凭据门面，供附属插件取用。

        门面是无状态只读投影，每次调用返回同一实例，避免附属插件各自
        复制一份账号字段清单。
        """

        return self._facade

    async def run_sign_in(
        self, force: bool = False, *, wait: bool = False
    ) -> list[dict[str, object]]:
        """执行一轮社区签到。

        本插件持有账号与签到编排，页面、调度与外部调用都经这个方法触发；
        结果列表由调用方决定落盘与展示形式。`wait` 只给定时触发用：排队等
        手头那轮跑完，而不是把当天这次机会直接让掉。
        """

        from auto_mas_core.host.core import ChangeGate

        # 旧宿主 SDK 还没有插件工作准入时保持原行为，避免配套升级顺序让签到
        # 整体不可用；配套宿主提供后，只登记这一轮实际签到（含排队等锁），
        # 不把常驻调度循环算作工作，宿主等待退出时据此先等本轮跑完。
        plugin_operation = getattr(ChangeGate, "plugin_operation", None)
        if plugin_operation is None:
            results = await self._sign.run(force=force, wait=wait)
        else:
            async with plugin_operation():
                results = await self._sign.run(force=force, wait=wait)
        if results:
            self._reports.save(results)
        return results

    async def on_enable(self) -> None:
        """插件启用时把宿主账号与签到开关搬进来。

        账号只搬一次：迁完落 `.migrated` 标记，用户之后在插件里增删账号不会
        被旧配置覆盖。签到/通知/启动开关也只在首次接管时继承宿主旧值，避免
        用户原来关掉的自动签到被重新打开，或宿主与插件同时各跑一条签到链。
        """

        from .handoff import apply_host_handoff
        from .migrate import migrate_host_accounts

        await super().on_enable()

        if await apply_host_handoff(self):
            from auto_mas_core.host.utils import get_logger

            get_logger("游戏社区").info("已从宿主配置接管签到与通知开关")

        count = migrate_host_accounts(self._facade.store)
        if count:
            from auto_mas_core.host.utils import get_logger

            get_logger("游戏社区").info(f"已从宿主配置迁移 {count} 个社区账号")
        self._scheduler.start()

    async def on_disable(self) -> None:
        """停用、卸载与拆卸都先停掉每日循环，再交给宿主收尾。"""

        await self._scheduler.stop()
        await super().on_disable()

    async def on_unload(self) -> None:
        """卸载前同样收掉每日循环，避免宿主进程里留下孤儿任务。"""

        await self._scheduler.stop()
        await super().on_unload()

    async def on_teardown(self) -> None:
        """拆卸前兜底取消循环；重复调用是幂等的。"""

        await self._scheduler.stop()
        await super().on_teardown()
