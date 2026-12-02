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
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
#   the GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com

"""旧宿主账号快照的迁移用例。"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from signflow.accounts_store import AccountsStore
from signflow.migrate import migrate_host_accounts, migration_marker

SNAPSHOT = {
    "uid-1": {
        "GameSignAccount": {
            "Name": "主账号",
            "Enabled": True,
            "LastSignDate": "2026-11-30T08:00:00+08:00",
            "SklandToken": "DPAPI:AAAA",
            "KuroToken": "plain-kuro",
            "MiyousheDeviceId": "device-1",
        }
    },
    "uid-2": {"GameSignAccount": {"Name": "备用", "Enabled": False}},
}


def _config(tmp_path: Path) -> object:
    return SimpleNamespace(config_path=tmp_path)


def test_reads_yaml_snapshot_without_decrypting_ciphertext(tmp_path: Path) -> None:
    import yaml

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "game_sign_accounts.yaml").write_text(
        yaml.safe_dump(SNAPSHOT), encoding="utf-8"
    )
    store = AccountsStore(tmp_path / "accounts.json")

    assert migrate_host_accounts(store, config=_config(config_dir)) == [
        "uid-1",
        "uid-2",
    ]

    records = {record.uid: record for record in store.load()}
    assert set(records) == {"uid-1", "uid-2"}
    assert records["uid-1"].name == "主账号"
    assert records["uid-1"].last_signed_on == "2026-11-30T08:00:00+08:00"
    # 快照里的密文原样接管，避免二次加密
    assert records["uid-1"].SklandToken.ciphertext() == "DPAPI:AAAA"
    assert records["uid-1"].KuroToken.plaintext() == "plain-kuro"
    assert records["uid-2"].enabled is False
    assert migration_marker(store).exists()


def test_reads_legacy_json_and_skips_after_marker(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "GameSignAccounts.json").write_text(
        json.dumps(SNAPSHOT, ensure_ascii=False), encoding="utf-8"
    )
    store = AccountsStore(tmp_path / "accounts.json")

    assert migrate_host_accounts(store, config=_config(config_dir)) == [
        "uid-1",
        "uid-2",
    ]
    # 删空账号后再次启动不能复活旧账号
    store.save([])
    assert migrate_host_accounts(store, config=_config(config_dir)) == []


def test_missing_snapshot_writes_nothing(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    store = AccountsStore(tmp_path / "accounts.json")

    assert migrate_host_accounts(store, config=_config(config_dir)) == []
    assert not store.path.exists()
    assert not migration_marker(store).exists()
