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

"""签到结果的落盘与读取。"""

from __future__ import annotations

import json

from signflow.reports import ReportStore


def test_load_without_file_returns_none(tmp_path) -> None:
    assert ReportStore(tmp_path / "last_sign.json").load() is None


def test_save_and_load_roundtrip(tmp_path) -> None:
    store = ReportStore(tmp_path / "last_sign.json")
    store.save([{"platform": "森空岛", "account": "主号", "status": "成功"}])

    payload = store.load()
    assert payload is not None
    assert payload["results"][0]["platform"] == "森空岛"
    assert payload["finished_at"]


def test_corrupt_file_is_treated_as_empty(tmp_path) -> None:
    path = tmp_path / "last_sign.json"
    path.write_text("{not json", encoding="utf-8")

    assert ReportStore(path).load() is None


def test_payload_without_results_is_ignored(tmp_path) -> None:
    path = tmp_path / "last_sign.json"
    path.write_text(json.dumps({"finished_at": "2026-01-01"}), encoding="utf-8")

    assert ReportStore(path).load() is None
