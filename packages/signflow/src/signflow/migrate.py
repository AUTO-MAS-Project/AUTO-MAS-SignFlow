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

"""把宿主遗留的社区账号搬到插件账号文件。

两条来源都要认：一是宿主配置里的 `GameSign_Accounts` 集合（旧版宿主），二是
宿主配置目录下的 `game_sign_accounts.yaml` / `GameSignAccounts.json` 快照（新版
宿主删掉账号节点后，旧用户的数据只剩这两个文件）。只做一次性搬运：迁完写
`.migrated` 标记，之后即使用户在插件里删空账号，也不会把旧账号搬回来。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .accounts_store import TOKEN_FIELDS, AccountRecord, AccountsStore, plain

__all__ = ["migrate_host_accounts", "migration_marker"]

MIGRATION_MARKER = "accounts.migrated"
LEGACY_ACCOUNT_FILES = ("game_sign_accounts.yaml", "GameSignAccounts.json")


def migration_marker(store: AccountsStore) -> Path:
    """返回迁移标记文件路径，与账号文件同目录。"""

    return store.path.with_name(MIGRATION_MARKER)


def _isoformat(value: object) -> str:
    """把宿主 `LastSignDate` 转成 ISO 字符串，转不了就留空。"""

    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return ""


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


def migrate_host_accounts(store: AccountsStore, *, config: object | None = None) -> int:
    """执行一次迁移，返回搬过来的账号数。

    已有账号文件或已有迁移标记时不动任何数据；宿主没有 `GameSign_Accounts`
    时同样直接返回，避免在纯新装环境下写空文件。
    """

    marker = migration_marker(store)
    if marker.exists() or store.load():
        return 0

    if config is None:
        from auto_mas_core.host.core import Config

        config = Config

    records = _read_accounts(config) or _read_legacy_file(config)
    if not records:
        return 0

    store.save(records)
    try:
        marker.write_text(
            datetime.now().isoformat(timespec="seconds"), encoding="utf-8"
        )
    except OSError:
        # 标记写不进去只会让下次启动重复检查一次「账号文件是否为空」，
        # 而账号文件非空本身就是幂等条件，不值得让插件启用失败。
        pass
    return len(records)
