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
from auto_mas_core.host.utils import get_logger
from fastapi import APIRouter

from .accounts import CommunityFacade
from .api import router as community_router
from .config import SignFlowConfig
from .reports import ReportStore
from .schedule import SignScheduler
from .sign import SignFacade

logger = get_logger("游戏社区")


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
        self._sign = SignFacade(self._facade)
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
            run_on_startup=settings.RunOnStartup,
        )

    def _note_cache_ttl(self) -> float:
        """读取本插件配置里的便笺缓存有效期（秒）。

        便笺缓存由 `signflow-notes` 持有，但缓存策略属于核心插件的配置面，
        所以由核心把配置值经门面交给它，避免两边各存一份默认值。
        """

        return float(self.config.Cache.ActivityTtlSeconds)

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

        results = await self._sign.run(force=force, wait=wait)
        if results:
            self._reports.save(results)
        return results

    async def on_enable(self) -> None:
        """插件启用时完成交接：搬账号、搬旧开关，再决定谁来跑每日循环。

        账号与开关都只搬一次（各自落标记），用户之后在插件里的改动不会被旧
        配置覆盖。宿主已经把 `GameSign_Accounts` 删掉的版本上前两步是空操作。
        """

        from .migrate import (
            mark_handover_signed,
            migrate_host_accounts,
            read_host_sign_settings,
        )

        await super().on_enable()
        count = migrate_host_accounts(self._facade.store)
        if count:
            logger.info(f"已从宿主配置迁移 {count} 个社区账号")
        await self._migrate_sign_settings()
        host = read_host_sign_settings()
        signed = mark_handover_signed(self._facade.store)
        if signed:
            logger.info(f"宿主今天已经签到过，{signed} 个新账号标记为今日已签")
        self._start_scheduler(host)

    async def _migrate_sign_settings(self) -> None:
        """把宿主旧版的签到开关搬进插件配置。

        只在插件配置仍是代码默认值时搬：一旦用户动过插件设置，就以插件为准。
        配置提交失败只告警、不落标记，下次启用会重试，不能因此挡住插件启用。
        """

        from .config import SignFields
        from .migrate import mark_settings_migrated, migrate_host_sign_settings

        settings = getattr(self.config, "Sign", None)
        if settings is None:
            return

        names = ("Enabled", "Notify", "RunOnStartup")
        fields = SignFields.model_fields
        plan = migrate_host_sign_settings(
            self._facade.store,
            current={name: getattr(settings, name) for name in names},
            defaults={name: fields[name].default for name in names},
        )
        if not plan:
            return

        try:
            for name, value in plan.items():
                setattr(settings, name, value)
            await self.config.commit()
        except Exception as error:  # noqa: BLE001 - 迁移失败不该挡住插件启用
            logger.warning(f"接管宿主签到开关失败，保留插件现有设置：{error}")
            return

        mark_settings_migrated(self._facade.store)
        logger.info(
            "已接管宿主签到开关："
            + "、".join(f"{name}={value}" for name, value in plan.items())
        )

    def _start_scheduler(self, host) -> None:
        """决定每日循环由谁跑。

        宿主版本还带着自己的游戏社区调度且它是开着的，插件就不能再起一条：
        两条循环各签一次，用户会收到两份通知、上游接口也会被打两遍。这种情况
        退到只读，把手动签到留给用户，并在日志里说清楚原因。
        """

        if host.exposed and host.enabled:
            reason = (
                "宿主仍在运行旧版游戏社区自动签到，已跳过插件每日签到循环以免重复签到；"
                "请在宿主设置里关闭旧版自动签到后重载插件"
            )
            logger.warning(reason)
            self._scheduler.block(reason)
            return

        self._scheduler.unblock()
        self._scheduler.start()
        if self.sign_settings().run_on_startup:
            self._scheduler.trigger_once()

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
