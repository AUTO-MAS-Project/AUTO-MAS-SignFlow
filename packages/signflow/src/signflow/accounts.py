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

"""账号与凭据门面：附属插件唯一的账号读取入口。

账号由本插件自己持有：`accounts_store.AccountsStore` 落一份带 DPAPI 加密
凭据的 JSON，宿主配置里不再保留 `GameSign_Accounts`。凭据字段名与平台注册表
来自本插件的 `providers` 模块，本模块只做投影，不复制第二份字段清单。凭据
原文只在本对象内传递，调用方不得写入日志、异常消息或前端响应。

写回也走这里：附属插件（签到、便笺）不读账号文件，凭据轮换与完成日期都经
`save_credential` / `mark_signed` 落盘。
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .accounts_store import TOKEN_FIELDS, AccountRecord, AccountsStore
from .platforms import PLATFORMS, PLATFORMS_BY_ID, PlatformSpec, resolve_platform_id

__all__ = ["CommunityAccount", "CommunityFacade", "CredentialConflict"]

# 与宿主 `LastSignDate` 的时区保持一致；只用来取日期，不参与格式化展示。
_UTC8 = timezone(timedelta(hours=8))


class CredentialConflict(RuntimeError):
    """刷新结果已过期：账号里的凭据在刷新期间被用户改过或清空。"""


@dataclass(frozen=True)
class CommunityAccount:
    """一个游戏社区账号组的只读投影。

    ``tokens`` 是按宿主凭据字段名索引的原文映射；只允许在进程内交给
    平台协议实现，禁止序列化、打印或写入任何持久化载体。

    设备字段只在米游社《绝区零》便笺签名时使用，其它场景一律留空。
    """

    uid: str
    name: str
    enabled: bool
    tokens: dict[str, str] = field(repr=False)
    device_id: str = field(default="", repr=False)
    device_fp: str = field(default="", repr=False)
    # 最近一次签到日期（本地时区的 YYYY-MM-DD）。签到插件据此跳过今日已签的账号，
    # 与宿主 `LastSignDate.strftime("%Y-%m-%d")` 的判据保持同一形态。
    last_signed_on: str = ""

    def has_token(self, token_field: str) -> bool:
        """判断某个平台凭据是否已配置。"""

        return bool(self.tokens.get(token_field, ""))


class CommunityFacade:
    """附属插件共用的账号、平台与代理读取入口。

    实例由核心插件在 `provides_services` 中暴露为 `signflow.community`，
    附属插件通过 `requires` 依赖该服务名后再取用。
    """

    __slots__ = (
        "_actions",
        "_actions_lock",
        "_note_cache_ttl",
        "_revision",
        "_store",
    )

    def __init__(
        self,
        note_cache_ttl: Callable[[], float] | None = None,
        store: AccountsStore | None = None,
    ) -> None:
        """接收便笺缓存有效期的读取函数与账号存储，两者都可注入便于测试。"""

        self._note_cache_ttl = note_cache_ttl
        self._store = store if store is not None else AccountsStore()
        self._revision = 0
        # 平台 id -> 登记它的插件 -> 该插件提供的操作。按插件分桶是为了让
        # 附属插件停用时一次撤干净，也让重复启用不会叠出重复按钮。
        self._actions: dict[str, dict[str, tuple[str, ...]]] = {}
        # 登记发生在插件启用/停用（事件循环线程），读取发生在处理请求时；
        # 两者不保证同线程，翻字典时加锁，避免并发下抛 RuntimeError。
        self._actions_lock = threading.Lock()

    @property
    def store(self) -> AccountsStore:
        """返回本门面持有的账号存储，供插件启停时的迁移复用。"""

        return self._store

    def revision(self) -> int:
        """返回账号数据的变更代数，供附属插件做缓存失效。

        计数只在进程内有效，够用：账号改动都发生在同一进程的门面上，缓存
        本来也不跨进程。附属插件把代数放进缓存键，改完账号下一轮自然重查。
        """

        return self._revision

    def _bump(self) -> None:
        self._revision += 1

    def note_cache_ttl(self) -> float:
        """返回便笺缓存有效期（秒），供便笺插件统一按插件配置取用。

        配置未绑定（插件尚未启用）或取值异常时退回 300 秒，与便笺插件的
        默认缓存行为保持一致，不能让一个读配置的失败拖垮便笺查询。
        """

        if self._note_cache_ttl is None:
            return 300.0
        try:
            return float(self._note_cache_ttl())
        except Exception:
            return 300.0

    def token_fields(self) -> tuple[str, ...]:
        """返回本插件登记的全部凭据字段名，顺序与平台注册表一致。"""

        return tuple(spec.token_field for spec in PLATFORMS)

    def platform_specs(self) -> tuple[PlatformSpec, ...]:
        """返回平台注册表：平台 id、凭据字段、词表键与签到目标。

        页面与接口只认这里给出的 id 和词表键：显示成什么语言由词表决定，
        一份凭据能签几个目标是平台自己的事，调用方不必写死任何一种。
        """

        return PLATFORMS

    def platform(self, platform: str) -> PlatformSpec:
        """按平台 id（或旧的显示名）取平台描述，未登记时抛出 `ValueError`。"""

        return PLATFORMS_BY_ID[resolve_platform_id(platform)]

    def token_field(self, platform: str) -> str:
        """返回某个社区平台对应的凭据字段名。

        平台 id（`skland`）与旧的平台显示名（`森空岛`）都认：便笺插件按
        活动定义里的中文平台名取凭据，新代码用 id，没有必要让两边各写一套
        对照。未登记时抛出 `ValueError`，便于调用方直接回显给用户。
        """

        return self.platform(platform).token_field

    def platforms(self) -> tuple[tuple[str, str], ...]:
        """返回（凭据字段名，平台显示名）的对照，顺序与平台注册表一致。

        保留给仍按显示名说话的老调用方；新代码改用 `platform_specs()`，拿
        id 与词表键，不再依赖任何一门语言的字符串。
        """

        return tuple((spec.token_field, spec.display_name) for spec in PLATFORMS)

    def register_platform_actions(
        self, owner: str, actions: Mapping[str, Iterable[str]]
    ) -> None:
        """登记某插件当前为平台提供的操作，例如「refresh」「sms_login」。

        可用操作取决于装了哪些附属插件，所以由插件自己登记、自己撤销：核心
        插件不猜谁会提供短信登录，页面也不必知道哪个插件在干活。按 owner
        覆盖登记，重复启用不会叠出重复项。平台 id 或旧显示名都认，写错直接
        报错——静默忽略只会让页面少一个按钮却查不出原因。
        """

        name = str(owner).strip()
        if not name:
            raise ValueError("登记平台操作必须给出插件名")
        table: dict[str, tuple[str, ...]] = {}
        for platform, items in actions.items():
            merged: list[str] = []
            for action in items:
                text = str(action).strip()
                if text and text not in merged:
                    merged.append(text)
            table[resolve_platform_id(platform)] = tuple(merged)

        # 按平台合并而不是整表替换：同一个插件可能分几次登记不同平台
        # （先启用的能力先登记），整表替换会把先前登记的平台悄悄抹掉。
        with self._actions_lock:
            self._actions[name] = {**self._actions.get(name, {}), **table}

    def unregister_platform_actions(self, owner: str) -> None:
        """撤销某插件登记的全部操作；没登记过是空操作。"""

        with self._actions_lock:
            self._actions.pop(str(owner).strip(), None)

    def platform_actions(self) -> dict[str, tuple[str, ...]]:
        """返回当前各平台可用的操作，跨插件汇总，键是平台 id。

        同一平台被多个插件支持时按登记顺序合并去重——比如短信登录与凭据刷新
        分别由两个插件提供，页面拿到的仍是这个平台的全集。
        """

        with self._actions_lock:
            tables = list(self._actions.values())

        merged: dict[str, list[str]] = {}
        for table in tables:
            for platform_id, items in table.items():
                bucket = merged.setdefault(platform_id, [])
                for action in items:
                    if action not in bucket:
                        bucket.append(action)

        # 按平台注册表顺序输出：同一份数据每次渲染的键序都一样，页面不会因为
        # 字典插入顺序抖动而重新排列按钮；注册表之外的平台排在后面。
        order = {spec.platform_id: index for index, spec in enumerate(PLATFORMS)}
        ordered = sorted(merged, key=lambda item: (order.get(item, len(order)), item))
        return {platform_id: tuple(merged[platform_id]) for platform_id in ordered}

    def actions_for(self, platform: str) -> tuple[str, ...]:
        """取单个平台当前可用的操作；未登记或没插件提供时返回空元组。"""

        return self.platform_actions().get(resolve_platform_id(platform), ())

    def _project(self, record: AccountRecord) -> CommunityAccount:
        """把一条存储记录投影成对外账号，凭据原文留在进程内。"""

        fields = self.token_fields()
        return CommunityAccount(
            uid=record.uid,
            name=record.name,
            enabled=record.enabled,
            tokens={name: record.token(name) for name in fields},
            device_id=record.miyoushe_device_id,
            device_fp=record.miyoushe_device_fp,
            last_signed_on=record.signed_on(),
        )

    def accounts(self) -> tuple[CommunityAccount, ...]:
        """按账号文件里的顺序返回全部社区账号的只读投影。"""

        return tuple(self._project(record) for record in self._store.load())

    def account(self, account_uid: str) -> CommunityAccount | None:
        """按账号组 uid 取单个投影；不存在时返回 `None`。"""

        target = str(account_uid).strip()
        if not target:
            return None
        for item in self.accounts():
            if item.uid == target:
                return item
        return None

    def proxy(self) -> str | None:
        """返回宿主当前配置的网络代理，未配置时为 `None`。"""

        from auto_mas_core.host.core import Config

        return Config.proxy

    async def save_credential(
        self,
        account_uid: str,
        field: str,
        value: str,
        *,
        expected: str | None = None,
    ) -> None:
        """把轮换后的凭据写回账号文件，不重置最近签到日期。

        与「用户改凭据」不同：签到或便笺刷新出来的 token 不是用户换的凭据，
        不该把当天已经记下的签到日期清掉。值没变时不重写文件，避免每次签到
        都把整份账号文件落一遍盘。

        `expected` 是发起刷新时读到的旧值。刷新等待上游响应期间，用户可能在
        账号页改掉或清空同一字段；此时写回会把用户的操作盖掉，所以比较和落盘
        放在存储锁内一次完成（`AccountsStore.update_token`），冲突时抛
        `CredentialConflict` 让调用方如实报告，而不是静默写回。
        """

        outcome = self._store.update_token(
            account_uid, field, str(value), expected=expected
        )
        if outcome == "missing":
            raise ValueError("账号不存在，无法保存凭据")
        if outcome == "conflict":
            raise CredentialConflict("凭据已在刷新期间被修改，本次结果未写回")
        if outcome == "saved":
            self._bump()

    async def mark_signed(self, account_uid: str) -> None:
        """记录账号最近一次签到日期为当前 UTC+8 时间。"""

        record = self._store.get(account_uid)
        if record is None:
            return
        self._store.upsert(record.with_signed_on(datetime.now(tz=_UTC8)))
        self._bump()

    def create_account(self, name: str = "新账号") -> CommunityAccount:
        """新建一个空账号；uid 由插件生成，不再依赖宿主账号组。"""

        record = AccountRecord(
            uid=uuid4().hex, name=str(name or "").strip() or "新账号"
        )
        self._store.upsert(record)
        self._bump()
        return self._project(record)

    def update_account(
        self,
        account_uid: str,
        *,
        name: str | None = None,
        enabled: bool | None = None,
        tokens: dict[str, str] | None = None,
        device_id: str | None = None,
        device_fp: str | None = None,
    ) -> CommunityAccount:
        """改名、启停或改凭据；未提供的字段保持原值。

        凭据传空串表示清除。字段名必须是平台注册表里的 `token_field`，否则
        直接报错——静默忽略会让页面以为保存成功，实际旧凭据还在用。
        """

        record = self._store.get(account_uid)
        if record is None:
            raise ValueError("账号不存在")
        payload = record.model_dump()
        if name is not None:
            payload["name"] = str(name).strip() or record.name
        if enabled is not None:
            payload["enabled"] = bool(enabled)
        if device_id is not None:
            payload["miyoushe_device_id"] = str(device_id)
        if device_fp is not None:
            payload["miyoushe_device_fp"] = str(device_fp)
        for field_name, value in (tokens or {}).items():
            if field_name not in TOKEN_FIELDS:
                raise ValueError(f"未知凭据字段：{field_name}")
            payload[field_name] = str(value)
        updated = AccountRecord.model_validate(payload)
        self._store.upsert(updated)
        self._bump()
        return self._project(updated)

    def delete_account(self, account_uid: str) -> bool:
        """删除账号；删掉返回 `True`，本来就不存在返回 `False`。"""

        removed = self._store.remove(str(account_uid).strip())
        if removed:
            self._bump()
        return removed
