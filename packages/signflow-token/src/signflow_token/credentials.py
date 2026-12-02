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
"""Token 获取门面：凭据状态盘点与刷新写回。

本模块不重新实现任何上游协议：格式校验交给宿主的 validate_* 函数，刷新交给
宿主的 refresh_skland_session_credential / refresh_taygedo_credential /
derive_miyoushe_cookie_token，写回交给核心插件的 save_credential。
上游改端点或改字段时，本插件跟着宿主动，不维护第二份协议实现。

凭据原文只在进程内传递：不写日志、不进异常消息、不出现在返回值里。
平台一律按核心插件平台注册表里的 id（`skland` / `miyoushe` / ...）寻址，
显示名与词表键由注册表给，本模块不维护第二份平台清单。
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from signflow.platforms import PlatformSpec

__all__ = ["TokenFacade"]

logger = logging.getLogger(__name__)


def _community() -> Any:
    """取核心插件的账号门面实例。

    宿主把方法包过一层 CallGate，require 拿到的是方法本身，要再调用一次
    才得到门面实例；这一步写错会拿到一个不可调用的包装对象。
    """

    from auto_mas_core import Plugin

    return Plugin.services.require("signflow.community")()


def _validators() -> dict[str, Callable[[str], object]]:
    """平台 id 到宿主本地格式校验函数的映射。

    键取自核心插件的平台注册表。未登记的平台按「暂不支持校验」处理：将来
    新增平台时这里不会抛 KeyError，状态页仍能把凭据列为已配置。
    """

    from signflow.protocols import (
        cloud_genshin,
        kuro,
        miyoushe,
        skland,
        taygedo,
    )

    return {
        "skland": skland.validate_skland_credential,
        "miyoushe": miyoushe.validate_miyoushe_cookie,
        "cloud_genshin": cloud_genshin.validate_cloud_genshin_token,
        "kuro": kuro.validate_kuro_credential,
        "taygedo": taygedo.validate_taygedo_credential,
    }


def _wanted(account_ids: Iterable[str] | None) -> set[str] | None:
    """把筛选参数收敛成 uid 集合；留空表示不筛选。"""

    if account_ids is None:
        return None
    selected = {str(item).strip() for item in account_ids if str(item).strip()}
    return selected or None


def _item(spec: PlatformSpec | None, field: str, raw: str) -> dict[str, object]:
    """生成单个平台的凭据状态条目。

    `spec` 为 `None` 表示账号里有这个字段、平台注册表却没有它：照样列出
    条目，把平台 id 与词表键留空，由调用方决定怎么展示这条异常。
    """

    platform_id = spec.platform_id if spec is not None else ""
    display = spec.display_name if spec is not None else ""
    legacy = spec.legacy if spec is not None else False
    item: dict[str, object] = {
        "field": field,
        "platformId": platform_id,
        "platform": display,
        "labelKey": spec.label_key if spec is not None else "",
        "legacy": legacy,
        "configured": bool(raw),
        "checked": True,
        "valid": False,
    }

    if not raw:
        # 云原神的旧字段留空是常态：米游社 Cookie 已经覆盖了同一个签到目标，
        # 说成「尚未配置」会让用户以为少配了一样东西。
        item["message"] = (
            "旧版字段，留空即可（米游社凭据已覆盖云原神）" if legacy else "尚未配置"
        )
        return item

    validator = _validators().get(platform_id)
    if validator is None:
        # 平台尚未登记校验实现：明确说没校验，不伪装成通过。
        item["checked"] = False
        item["message"] = "该平台暂不支持本地校验"
        return item

    try:
        validator(raw)
    except ValueError as error:
        item["message"] = str(error)
        return item

    item["valid"] = True
    item["message"] = "凭据格式有效"
    return item


def _refresh_item(
    spec: PlatformSpec | None, field: str, *, refreshed: bool, message: str
) -> dict[str, object]:
    """生成单条刷新结果；平台 id 与词表键始终带上，页面不必再查表。"""

    return {
        "field": field,
        "platformId": spec.platform_id if spec is not None else "",
        "platform": spec.display_name if spec is not None else "",
        "labelKey": spec.label_key if spec is not None else "",
        "legacy": spec.legacy if spec is not None else False,
        "refreshed": refreshed,
        "message": message,
    }


async def _refresh_skland(raw: str, proxy: str | None) -> str:
    """用宿主实现刷新森空岛凭据：只换 token，cred 与 userId 不变。"""

    from signflow.http import create_community_client
    from signflow.protocols import skland

    credential = skland.parse_skland_credential(raw)
    device_id = await skland.get_cached_device_id(proxy)
    async with create_community_client(proxy) as client:
        updated = await skland.refresh_skland_session_credential(
            client, credential, device_id
        )
    return skland.serialize_skland_credential(updated)


async def _refresh_taygedo(raw: str, proxy: str | None) -> str:
    """用宿主实现刷新塔吉多凭据；refreshToken 成对轮换由宿主保证。"""

    from signflow.protocols import taygedo

    updated = await taygedo.refresh_taygedo_credential(raw, proxy=proxy)
    return taygedo.serialize_taygedo_credential(updated)


async def _refresh_miyoushe(raw: str, proxy: str | None) -> str:
    """用 stoken 派生新的 cookie_token，再合并回原 Cookie 串。"""

    from signflow.protocols import miyoushe

    session = miyoushe.prepare_miyoushe_session(raw)
    stoken = str(
        session.cookies.get("stoken_v2") or session.cookies.get("stoken") or ""
    ).strip()
    mid = str(session.cookies.get("mid") or "").strip()
    if not stoken or not mid:
        raise ValueError("米游社凭据缺少 stoken 或 mid，无法自动刷新")
    cookie_token, _ = await miyoushe.derive_miyoushe_cookie_token(
        stoken, mid, session.uid, proxy
    )
    # 合并而不是重建：全量 Cookie 可能带服务端兼容字段，重建会裁掉它们。
    return miyoushe.merge_miyoushe_cookie_update(raw, f"cookie_token={cookie_token}")


async def _refresh_one(spec: PlatformSpec | None, raw: str, proxy: str | None) -> str:
    """按平台 id 分派刷新实现；没接通刷新的平台明确报错，不返回原值。

    只认注册表里的 id；显示名仅用于拼给人看的提示，改了显示名不会刷错平台。
    `spec` 为 `None` 表示账号里有这个字段、平台注册表却没有它。
    """

    platform_id = spec.platform_id if spec is not None else ""
    if platform_id == "skland":
        return await _refresh_skland(raw, proxy)
    if platform_id == "miyoushe":
        return await _refresh_miyoushe(raw, proxy)
    if platform_id == "taygedo":
        return await _refresh_taygedo(raw, proxy)
    display = spec.display_name if spec is not None else ""
    raise ValueError(
        f"{display or '该平台'}凭据暂不支持自动刷新，请在帐号管理中重新获取"
    )


async def _persist(
    account_uid: str, field: str, raw: str, *, expected: str | None = None
) -> None:
    """把新凭据写回账号库。

    凭据的唯一真源是核心插件的 ``data/signflow/accounts.json``：宿主配置里
    早已没有社区账号字段，写宿主只会让轮换后的新值落在一个没人读的地方，
    下一次签到仍拿着旧 token。``save_credential`` 由核心插件提供，内部会
    加密落盘并递增 revision。

    ``expected`` 是发起刷新时读到的旧值；核心插件在同一把锁里比较并写回，
    用户在等待期间改过凭据时抛 ``CredentialConflict``，不覆盖用户的新值。
    """

    await _community().save_credential(account_uid, field, raw, expected=expected)


# 本插件真正接通的平台操作：凭据刷新与库街区短信登录各归各的入口。
# 登记到核心门面后由 /metadata 之类的接口直接对外宣告，插件停用时一并消失。
SUPPORTED_ACTIONS: dict[str, tuple[str, ...]] = {
    "skland": ("refresh",),
    "miyoushe": ("refresh",),
    "taygedo": ("refresh",),
    "kuro": ("sms_login",),
}


def register_actions() -> None:
    """把本插件能提供的操作登记到核心门面；插件启用时调用。

    登记失败只记日志：核心门面不在时页面至多少几个按钮，不该让整个 Token
    插件（凭据状态、刷新、短信登录）都启用不了。
    """

    try:
        _community().register_platform_actions("signflow.token", SUPPORTED_ACTIONS)
    except Exception as error:  # noqa: BLE001 - 登记失败不该挡住插件启用
        logger.warning(f"登记平台操作失败，页面将不显示刷新/登录入口：{error}")


def _can_refresh(spec: PlatformSpec | None) -> bool:
    """判断这个平台的凭据能不能走「刷新」这一操作。

    云原神与库街区的凭据没有可用的刷新端点：它们的字段照样在状态里列出，
    但不该出现在刷新范围里，否则「刷新全部」会每轮抛一次 ValueError。
    """

    if spec is None:
        return False
    return "refresh" in SUPPORTED_ACTIONS.get(spec.platform_id, ())


def unregister_actions() -> None:
    """插件停用时撤销登记：能力随插件消失，页面不该再给出按钮。"""

    try:
        _community().unregister_platform_actions("signflow.token")
    except Exception:
        # 核心插件可能已经先停了，这时没有门面可撤，也没有页面在读。
        return


class TokenFacade:
    """凭据状态与刷新的唯一入口，由 Token 插件暴露为服务。"""

    __slots__ = ()

    def status(
        self, account_ids: Iterable[str] | None = None
    ) -> tuple[dict[str, object], ...]:
        """按账号组盘点各平台凭据的配置与格式状态。"""

        community = _community()
        specs = {spec.token_field: spec for spec in community.platform_specs()}
        wanted = _wanted(account_ids)
        fields = community.token_fields()

        rows: list[dict[str, object]] = []
        for account in community.accounts():
            if wanted is not None and account.uid not in wanted:
                continue
            rows.append(
                {
                    "uid": account.uid,
                    "name": account.name,
                    "enabled": account.enabled,
                    "items": [
                        _item(specs.get(field), field, account.tokens.get(field, ""))
                        for field in fields
                    ],
                }
            )
        return tuple(rows)

    async def refresh(
        self, account_uid: str, fields: Iterable[str] | None = None
    ) -> dict[str, object]:
        """刷新指定账号的凭据并写回；单个平台失败不影响其他平台。"""

        from signflow.accounts import CredentialConflict

        community = _community()
        account = community.account(account_uid)
        if account is None:
            raise ValueError("请选择一个已保存的社区账号")

        specs = {spec.token_field: spec for spec in community.platform_specs()}
        configured = [
            item for item in community.token_fields() if account.tokens.get(item)
        ]
        requested = list(fields) if fields else configured
        targets = [
            item
            for item in requested
            if account.tokens.get(item) and _can_refresh(specs.get(item))
        ]
        if not targets:
            raise ValueError(
                "该账号的凭据暂不支持自动刷新"
                if configured
                else "该账号还没有可刷新的凭据"
            )
        proxy = community.proxy()
        items: list[dict[str, object]] = []
        for field in targets:
            spec = specs.get(field)
            try:
                updated = await _refresh_one(spec, account.tokens[field], proxy)
            except ValueError as error:
                items.append(
                    _refresh_item(spec, field, refreshed=False, message=str(error))
                )
                continue

            if updated == account.tokens[field]:
                items.append(
                    _refresh_item(spec, field, refreshed=True, message="凭据仍然有效")
                )
                continue

            try:
                await _persist(
                    account.uid, field, updated, expected=account.tokens[field]
                )
            except CredentialConflict:
                # 用户已改过这个字段：保留用户的新值，只如实报告本次未写回。
                items.append(
                    _refresh_item(
                        spec,
                        field,
                        refreshed=False,
                        message="刷新期间凭据已被修改，已保留新值，本次结果未写回",
                    )
                )
                continue
            except Exception:
                # 写回失败不能让用户以为已经好了；上游已消费旧凭据时尤其如此。
                items.append(
                    _refresh_item(
                        spec,
                        field,
                        refreshed=False,
                        message="刷新成功但写回失败，请重试",
                    )
                )
                continue

            items.append(
                _refresh_item(spec, field, refreshed=True, message="凭据已更新")
            )

        return {"uid": account.uid, "items": items}
