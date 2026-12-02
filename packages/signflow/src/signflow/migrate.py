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

"""把宿主遗留的社区账号与签到开关搬到插件。

账号有两条来源：一是宿主配置里的 `GameSign_Accounts` 集合（旧版宿主），二是
宿主配置目录下的 `game_sign_accounts.yaml` / `GameSignAccounts.json` 快照（新版
宿主删掉账号节点后，旧用户的数据只剩这两个文件）。只做一次性搬运：迁完写
`.migrated` 标记，之后即使用户在插件里删空账号，也不会把旧账号搬回来。

开关是另一件事：宿主旧版 `ToolsConfig.GameSign` 里的 `Enabled`、`NotifyEnabled`、
`RunOnStartup` 与 `LastSignDate` 描述的是「用户本来打算怎么签到」。只搬账号不搬
开关的话，原先关着自动签到的用户启用插件后会在 08:00 被自动签到并收到通知，
所以这里把开关一并接管，规则见 `migrate_host_sign_settings`。"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .accounts_store import TOKEN_FIELDS, AccountRecord, AccountsStore, plain

__all__ = [
    "HostSignSettings",
    "mark_handover_signed",
    "mark_settings_migrated",
    "migrate_host_accounts",
    "migrate_host_sign_settings",
    "migration_marker",
    "read_host_sign_settings",
    "settings_marker",
]

MIGRATION_MARKER = "accounts.migrated"
SETTINGS_MARKER = "settings.migrated"
LEGACY_ACCOUNT_FILES = ("game_sign_accounts.yaml", "GameSignAccounts.json")

_UTC8 = timezone(timedelta(hours=8))

# 宿主 `GameSignAccountFields.LastSignDate` 的默认值就是 2000-01-01，表示「从未
# 签到」。它会被原样带进迁移结果，若不折成空串，面板会显示成 2000 年签过，
# 「按日期去重」也会把这条假记录当成真实历史。
_NEVER_SIGNED_BEFORE = datetime(2020, 1, 1, tzinfo=_UTC8)


def migration_marker(store: AccountsStore) -> Path:
    """返回账号迁移标记文件路径，与账号文件同目录。"""

    return store.path.with_name(MIGRATION_MARKER)


def settings_marker(store: AccountsStore) -> Path:
    """返回开关迁移标记文件路径，与账号文件同目录。"""

    return store.path.with_name(SETTINGS_MARKER)


def _isoformat(value: object) -> str:
    """把宿主 `LastSignDate` 转成 ISO 字符串；转不了、或是占位日期就留空。"""

    moment: datetime | None = None
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if moment is None:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_UTC8)
    return "" if moment < _NEVER_SIGNED_BEFORE else moment.isoformat()


def _read_accounts(config: object) -> list[AccountRecord]:
    """把宿主账号组投影成插件记录；宿主没有该节点时返回空列表。"""

    tools = getattr(config, "ToolsConfig", None)
    collection = getattr(tools, "GameSign_Accounts", None)
    if collection is None:
        return []

    records: list[AccountRecord] = []
    try:
        items = list(collection.items())
    except Exception:
        return []

    for raw_uid, entry in items:
        group = getattr(entry, "GameSignAccount", None)
        if group is None:
            continue
        record = AccountRecord(
            uid=str(raw_uid),
            name=str(getattr(group, "Name", "") or "账号 1"),
            enabled=bool(getattr(group, "Enabled", True)),
            last_signed_on=_isoformat(getattr(group, "LastSignDate", None)),
            miyoushe_device_id=plain(getattr(group, "MiyousheDeviceId", "")),
            miyoushe_device_fp=plain(getattr(group, "MiyousheDeviceFp", "")),
        )
        for field in TOKEN_FIELDS:
            record = record.with_token(field, plain(getattr(group, field, "")))
        records.append(record)
    return records


def _read_legacy_file(config: object) -> list[AccountRecord]:
    """读宿主配置目录里的账号快照；文件不存在或读不动时返回空列表。"""

    config_path = getattr(config, "config_path", None)
    if config_path is None:
        return []
    roots = [Path(config_path)]
    for name in LEGACY_ACCOUNT_FILES:
        for root in roots:
            path = root / name
            if not path.exists():
                continue
            try:
                if path.suffix == ".json":
                    payload = json.loads(path.read_text(encoding="utf-8"))
                else:
                    import yaml

                    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            records = _records_from_payload(payload)
            if records:
                return records
    return []


def _records_from_payload(payload: Any) -> list[AccountRecord]:
    """把 `{uid: {"GameSignAccount": {...}}}` 快照投影成插件记录。"""

    if not isinstance(payload, dict):
        return []
    source = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    records: list[AccountRecord] = []
    for raw_uid, entry in source.items():
        group = entry.get("GameSignAccount") if isinstance(entry, dict) else None
        if not isinstance(group, dict):
            continue
        record = AccountRecord(
            uid=str(raw_uid),
            name=str(group.get("Name") or "账号 1"),
            enabled=bool(group.get("Enabled", True)),
            last_signed_on=_isoformat(group.get("LastSignDate")),
            miyoushe_device_id=str(group.get("MiyousheDeviceId") or ""),
            miyoushe_device_fp=str(group.get("MiyousheDeviceFp") or ""),
        )
        for field in TOKEN_FIELDS:
            record = record.with_token(field, str(group.get(field) or ""))
        records.append(record)
    return records


def migrate_host_accounts(
    store: AccountsStore, *, config: object | None = None
) -> list[str]:
    """执行一次迁移，返回搬过来的账号 uid 列表。

    已有账号文件或已有迁移标记时不动任何数据；宿主没有 `GameSign_Accounts`
    时同样直接返回空列表，避免在纯新装环境下写空文件。返回 uid 而不是条数，
    是因为调用方还要拿这份名单去补「宿主今天已签」——只补本次搬进来的账号，
    用户之后新建的账号不能被宿主的全局标记带上。
    """

    marker = migration_marker(store)
    if marker.exists() or store.load():
        return []

    if config is None:
        from auto_mas_core.host.core import Config

        config = Config

    records = _read_accounts(config) or _read_legacy_file(config)
    if not records:
        return []

    store.save(records)
    try:
        marker.write_text(
            datetime.now().isoformat(timespec="seconds"), encoding="utf-8"
        )
    except OSError:
        # 标记写不进去只会让下次启动重复检查一次「账号文件是否为空」，
        # 而账号文件非空本身就是幂等条件，不值得让插件启用失败。
        pass
    return [record.uid for record in records]


@dataclass(frozen=True)
class HostSignSettings:
    """宿主旧版 `ToolsConfig.GameSign` 的一组开关。

    新版宿主（#10 之后）已经把整个 `GameSign` 节点删掉，所以每一项都可能读不到：
    `exposed=False` 表示这个宿主版本没有旧调度，插件的每日循环可以独占签到；
    `exposed=True` 且 `enabled=True` 表示宿主自己的签到还在跑，插件再起一条循环
    就会同一天签两次。
    """

    exposed: bool = False
    enabled: bool = False
    notify: bool = False
    run_on_startup: bool = False
    last_sign_date: datetime | None = None


def _as_bool(value: object) -> bool:
    """把宿主配置里的开关读成布尔值，只认明确的真值。"""

    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


def _as_datetime(value: object) -> datetime | None:
    """把宿主的时间字段读成 `datetime`；读不出来就当作没有记录。"""

    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def read_host_sign_settings(config: object | None = None) -> HostSignSettings:
    """读取宿主旧版游戏社区开关。

    `config` 缺省时取宿主全局 `Config`。宿主没有该节点、或读配置时抛错，一律
    返回 `exposed=False`：宁可当作「没有旧调度」，也不要让一次属性访问失败
    把插件启用挡下来。
    """

    if config is None:
        try:
            from auto_mas_core.host.core import Config

            config = Config
        except Exception:
            return HostSignSettings()

    try:
        tools = getattr(config, "ToolsConfig", None)
        group = getattr(tools, "GameSign", None) if tools is not None else None
    except Exception:
        return HostSignSettings()
    if group is None:
        return HostSignSettings()

    return HostSignSettings(
        exposed=True,
        enabled=_as_bool(getattr(group, "Enabled", False)),
        notify=_as_bool(getattr(group, "NotifyEnabled", False)),
        run_on_startup=_as_bool(getattr(group, "RunOnStartup", False)),
        last_sign_date=_as_datetime(getattr(group, "LastSignDate", None)),
    )


def migrate_host_sign_settings(
    store: AccountsStore,
    *,
    current: Mapping[str, object],
    defaults: Mapping[str, object],
    config: object | None = None,
) -> dict[str, object]:
    """算出该把宿主旧开关搬成插件配置的哪些字段。

    只在「用户还没在插件里做过选择」时才算数：`current` 里任何一项与代码默认值
    不同，就整体返回空字典——用户既然动过插件设置，就以插件里的为准，不能拿
    宿主旧值覆盖回去。

    返回空字典的三种含义对调用方没区别：宿主没有旧节点、已经迁过一次、用户
    已自行设置。真正写配置与写标记由调用方完成（见 `mark_settings_migrated`），
    这样配置提交失败时不会留下「迁过了」的假象。
    """

    if settings_marker(store).exists():
        return {}

    host = read_host_sign_settings(config)
    if not host.exposed:
        return {}

    for name, value in current.items():
        if name in defaults and value != defaults[name]:
            return {}

    plan: dict[str, object] = {
        "Enabled": host.enabled,
        "Notify": host.notify,
        "RunOnStartup": host.run_on_startup,
    }
    return {name: value for name, value in plan.items() if defaults.get(name) != value}


def mark_settings_migrated(store: AccountsStore) -> None:
    """写完插件配置后落标记，避免下次启用再把宿主旧值搬一遍。"""

    try:
        settings_marker(store).write_text(
            datetime.now().isoformat(timespec="seconds"), encoding="utf-8"
        )
    except OSError:
        # 标记写不进去只会让下次启用重算一遍，而「用户已选择」与值相同本身就是
        # 幂等条件，不值得让插件启用失败。
        pass


def mark_handover_signed(
    store: AccountsStore,
    uids: Iterable[str],
    *,
    host: HostSignSettings | None = None,
) -> int:
    """把宿主「今天已签」的全局标记补到本次刚迁进来的账号上。

    宿主旧版的 `GameSign.LastSignDate` 是全局的：今天跑过一次就不再跑。插件按
    账号记日期，接管当天若不补这一笔，刚迁进来的账号会在同一天被再签一遍。

    `uids` 只该是本次 `migrate_host_accounts` 的返回值：那个全局标记对用户后来
    在插件里新建、还从没签过的账号没有意义，补上去会让它当天被直接跳过。
    `host` 可以让调用方把已经读好的宿主开关传进来，省一次配置访问。
    """

    targets = {str(uid) for uid in uids}
    if not targets:
        return 0
    stamp = (host or read_host_sign_settings()).last_sign_date
    if stamp is None:
        return 0
    moment = stamp if stamp.tzinfo else stamp.replace(tzinfo=_UTC8)
    try:
        moment = moment.astimezone(_UTC8)
    except (OverflowError, ValueError):
        return 0
    if moment.date() != datetime.now(tz=_UTC8).date():
        return 0
    return store.mark_signed_on(moment, only_empty=True, uids=targets)
