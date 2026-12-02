#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of SignFlow.

#   SignFlow is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.

#   SignFlow is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with SignFlow. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com

"""宿主旧版签到开关的交接：默认值、迁移条件、当日去重与「谁来跑循环」。

宿主 `ToolsConfig.GameSign` 的 `Enabled` / `NotifyEnabled` / `RunOnStartup` 全默认
关闭，插件曾经把其中两个默认成开启：只搬账号不搬开关，原先关着自动签到的用户
启用插件后会在 08:00 被自动签到并收到通知。这一组用例把「默认值一致」「只在用户
没做过选择时迁移」「宿主的全局『今天已签』只补到本次迁进来的账号」三件事钉死。
"""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from signflow.accounts import CommunityFacade
from signflow.accounts_store import AccountRecord, AccountsStore
from signflow.config import SignFields
from signflow.migrate import (
    HostSignSettings,
    mark_handover_signed,
    mark_settings_migrated,
    migrate_host_sign_settings,
    read_host_sign_settings,
    settings_marker,
)

UTC8 = timezone(timedelta(hours=8))
DEFAULTS = {"Enabled": False, "Notify": False, "RunOnStartup": False}


def _host(**game_sign: object) -> object:
    """构造只带旧版 `GameSign` 节点的宿主配置替身。"""

    return SimpleNamespace(
        ToolsConfig=SimpleNamespace(GameSign=SimpleNamespace(**game_sign))
    )


def _store(tmp_path: Path) -> AccountsStore:
    return AccountsStore(tmp_path / "accounts.json")


def _seed(store: AccountsStore, *rows: tuple[str, str]) -> None:
    store.save(
        [AccountRecord(uid=uid, name=uid, last_signed_on=stamp) for uid, stamp in rows]
    )


def test_plugin_defaults_match_host_defaults() -> None:
    """插件三个开关的默认值必须与宿主一致，否则启用插件就替用户做了决定。"""

    for name in ("Enabled", "Notify", "RunOnStartup"):
        assert SignFields.model_fields[name].default is False, name


def test_reads_host_switches_including_strings() -> None:
    stamp = datetime(2026, 12, 2, 8, 0, tzinfo=UTC8)
    host = read_host_sign_settings(
        _host(
            Enabled="true",
            NotifyEnabled=0,
            RunOnStartup=True,
            LastSignDate=stamp,
        )
    )

    assert host == HostSignSettings(
        exposed=True,
        enabled=True,
        notify=False,
        run_on_startup=True,
        last_sign_date=stamp,
    )


def test_host_without_game_sign_node_is_not_exposed() -> None:
    """新版宿主已经删掉整个节点，插件据此独占调度。"""

    assert read_host_sign_settings(SimpleNamespace(ToolsConfig=SimpleNamespace())) == (
        HostSignSettings()
    )
    assert read_host_sign_settings(object()) == HostSignSettings()


def test_migrates_host_switches_when_plugin_untouched(tmp_path: Path) -> None:
    store = _store(tmp_path)

    plan = migrate_host_sign_settings(
        store,
        config=_host(Enabled=True, NotifyEnabled=True, RunOnStartup=False),
        current=dict(DEFAULTS),
        defaults=DEFAULTS,
    )

    assert plan == {"Enabled": True, "Notify": True}


def test_nothing_to_migrate_when_host_already_matches_defaults(tmp_path: Path) -> None:
    store = _store(tmp_path)

    assert (
        migrate_host_sign_settings(
            store,
            config=_host(Enabled=False, NotifyEnabled=False),
            current=dict(DEFAULTS),
            defaults=DEFAULTS,
        )
        == {}
    )


def test_user_choice_in_plugin_wins_over_host(tmp_path: Path) -> None:
    """用户在插件设置里动过任何一项，就整体不迁，不能用宿主旧值盖回去。"""

    store = _store(tmp_path)

    assert (
        migrate_host_sign_settings(
            store,
            config=_host(Enabled=True, NotifyEnabled=True),
            current={"Enabled": True, "Notify": False, "RunOnStartup": False},
            defaults=DEFAULTS,
        )
        == {}
    )


def test_marker_stops_second_migration(tmp_path: Path) -> None:
    store = _store(tmp_path)
    host = _host(Enabled=True, NotifyEnabled=True)

    assert migrate_host_sign_settings(
        store, config=host, current=dict(DEFAULTS), defaults=DEFAULTS
    )
    mark_settings_migrated(store)
    assert settings_marker(store).exists()
    # 用户之后在插件里关掉，再次启用时不能被宿主旧值重新打开
    assert (
        migrate_host_sign_settings(
            store,
            config=host,
            current={"Enabled": False, "Notify": False, "RunOnStartup": False},
            defaults=DEFAULTS,
        )
        == {}
    )


def test_handover_marks_only_accounts_without_date(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _seed(
        store,
        ("has", "2026-11-30T08:00:00+08:00"),
        ("empty", ""),
    )
    today = datetime.now(tz=UTC8).replace(hour=8, minute=0, second=0, microsecond=0)
    host = HostSignSettings(exposed=True, last_sign_date=today)

    assert mark_handover_signed(store, ["has", "empty"], host=host) == 1

    records = {record.uid: record for record in store.load()}
    assert records["has"].last_signed_on == "2026-11-30T08:00:00+08:00"
    assert records["empty"].signed_on() == today.strftime("%Y-%m-%d")


def test_handover_ignores_accounts_created_after_migration(tmp_path: Path) -> None:
    """宿主的全局标记只属于迁进来的账号；后来新建的账号不能被它标成今日已签。"""

    store = _store(tmp_path)
    _seed(store, ("migrated", ""), ("later", ""))
    today = datetime.now(tz=UTC8)

    assert (
        mark_handover_signed(
            store,
            ["migrated"],
            host=HostSignSettings(exposed=True, last_sign_date=today),
        )
        == 1
    )

    records = {record.uid: record for record in store.load()}
    assert records["migrated"].signed_on() == today.strftime("%Y-%m-%d")
    assert records["later"].last_signed_on == ""


def test_handover_without_migrated_accounts_does_nothing(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _seed(store, ("empty", ""))
    today = datetime.now(tz=UTC8)

    assert (
        mark_handover_signed(
            store, [], host=HostSignSettings(exposed=True, last_sign_date=today)
        )
        == 0
    )
    assert store.load()[0].last_signed_on == ""


def test_handover_ignores_other_days(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _seed(store, ("empty", ""))
    yesterday = datetime.now(tz=UTC8) - timedelta(days=1)

    assert (
        mark_handover_signed(
            store, ["empty"], host=HostSignSettings(last_sign_date=yesterday)
        )
        == 0
    )
    assert store.load()[0].last_signed_on == ""


def test_handover_without_host_date_writes_nothing(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _seed(store, ("empty", ""))

    assert (
        mark_handover_signed(
            store, ["empty"], host=HostSignSettings(exposed=True, enabled=True)
        )
        == 0
    )
    assert not store.load()[0].last_signed_on


def test_concurrent_handover_marks_each_account_once(tmp_path: Path) -> None:
    """并发启动（多个窗口同时启用插件）不能让同一条记录被写坏或漏写。"""

    store = _store(tmp_path)
    _seed(store, *[(f"uid-{index}", "") for index in range(32)])
    today = datetime.now(tz=UTC8)

    uids = [f"uid-{index}" for index in range(32)]
    host = HostSignSettings(exposed=True, last_sign_date=today)
    counts: list[int] = []
    threads = [
        threading.Thread(
            target=lambda: counts.append(mark_handover_signed(store, uids, host=host))
        )
        for _ in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    records = store.load()
    assert len(records) == 32
    assert all(record.signed_on() == today.strftime("%Y-%m-%d") for record in records)
    # 一共只该有 32 次改动：先跑完的线程写一条，后面的线程看到已有日期就跳过
    assert sum(counts) == 32


class _FakeConfig:
    """插件配置替身：只记 `commit` 次数，字段就是普通属性。"""

    def __init__(self, **sign: object) -> None:
        self.Sign = SimpleNamespace(
            **{
                "Enabled": False,
                "Time": "08:00",
                "Notify": False,
                "RunOnStartup": False,
            }
            | sign
        )
        self.Cache = SimpleNamespace(ActivityTtlSeconds=180)
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


def _plugin(tmp_path: Path, **sign: object):
    from signflow.plugin import Plugin

    config = _FakeConfig(**sign)
    plugin = Plugin(config=config)
    plugin._facade = CommunityFacade(store=_store(tmp_path))
    return plugin, config


def test_on_enable_starts_loop_even_when_host_switch_is_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """宿主旧开关还开着也照常起循环：两边都按账号日期去重，不会重复提交。"""

    plugin, config = _plugin(tmp_path)
    monkeypatch.setattr(
        "signflow.migrate.read_host_sign_settings",
        lambda *_args, **_kwargs: HostSignSettings(
            exposed=True, enabled=True, notify=True, run_on_startup=True
        ),
    )

    async def scenario() -> None:
        await plugin.on_enable()
        assert isinstance(plugin._scheduler._handle, asyncio.Task)
        await plugin._scheduler.stop()

    asyncio.run(scenario())

    assert config.commits == 1
    assert (config.Sign.Enabled, config.Sign.Notify) == (True, True)
    assert settings_marker(plugin._facade.store).exists()


def test_on_enable_starts_loop_when_host_schedule_is_gone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plugin, config = _plugin(tmp_path)
    monkeypatch.setattr(
        "signflow.migrate.read_host_sign_settings",
        lambda *_args, **_kwargs: HostSignSettings(),
    )

    async def scenario() -> None:
        await plugin.on_enable()
        handle = plugin._scheduler._handle
        assert isinstance(handle, asyncio.Task)
        await plugin._scheduler.stop()
        assert handle.cancelled() or handle.done()

    asyncio.run(scenario())
    assert config.commits == 0


def test_run_on_startup_signs_once_after_enable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """宿主 `RunOnStartup` 的语义：启用后立刻跑一轮，但只跑一轮。"""

    plugin, _config = _plugin(tmp_path, Enabled=True, RunOnStartup=True)
    calls: list[bool] = []

    async def fake_run(force: bool = False, *, wait: bool = False):
        calls.append(wait)
        return []

    monkeypatch.setattr(plugin, "run_sign_in", fake_run)
    monkeypatch.setattr(
        "signflow.migrate.read_host_sign_settings",
        lambda *_args, **_kwargs: HostSignSettings(
            exposed=True, enabled=False, run_on_startup=True
        ),
    )

    async def scenario() -> None:
        await plugin.on_enable()
        await asyncio.sleep(0.05)
        await plugin._scheduler.stop()

    asyncio.run(scenario())
    assert calls == [True]


def test_run_on_startup_is_skipped_when_daily_sign_is_off(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """每日自动签到关着时，`RunOnStartup` 也不该偷偷签一轮。"""

    plugin, _config = _plugin(tmp_path, Enabled=False, RunOnStartup=True)
    calls: list[bool] = []

    async def fake_run(force: bool = False, *, wait: bool = False):
        calls.append(wait)
        return []

    monkeypatch.setattr(plugin, "run_sign_in", fake_run)
    monkeypatch.setattr(
        "signflow.migrate.read_host_sign_settings",
        lambda *_args, **_kwargs: HostSignSettings(exposed=True, enabled=True),
    )

    async def scenario() -> None:
        await plugin.on_enable()
        await asyncio.sleep(0.05)
        await plugin._scheduler.stop()

    asyncio.run(scenario())
    assert calls == []


def test_migration_folds_the_host_placeholder_date(tmp_path: Path) -> None:
    """宿主把「从未签到」写成 2000-01-01；迁进来必须还原成「没有记录」。"""

    import json

    from signflow.migrate import migrate_host_accounts

    store = _store(tmp_path)
    (tmp_path / "GameSignAccounts.json").write_text(
        json.dumps(
            {
                "data": {
                    "1001": {
                        "GameSignAccount": {
                            "Name": "旧账号",
                            "LastSignDate": "2000-01-01T00:00:00+08:00",
                        }
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert migrate_host_accounts(
        store, config=SimpleNamespace(config_path=tmp_path)
    ) == ["1001"]
    assert store.load()[0].last_signed_on == ""
    # 第二次启用不能再搬一遍
    assert (
        migrate_host_accounts(store, config=SimpleNamespace(config_path=tmp_path)) == []
    )
