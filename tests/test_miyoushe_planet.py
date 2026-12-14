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
"""星布谷地米游社签到契约：活动 ID、独立 luna 路径与专用请求头。"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from signflow.protocols import miyoushe

COOKIE = "stuid=100000001; cookie_token=token"


class _FakeResponse:
    """`_safe_json_parse` 只需要 text 与 json()。"""

    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload
        self.text = json.dumps(payload, ensure_ascii=False)

    def json(self) -> dict[str, object]:
        return self._payload


class _RecordingClient:
    """记录请求并固定返回一份响应，替代真实社区 HTTP 客户端。"""

    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    async def __aenter__(self) -> "_RecordingClient":
        return self

    async def __aexit__(self, *args: object) -> bool:
        return False

    async def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("GET", url, kwargs))
        return _FakeResponse(self.payload)

    async def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(("POST", url, kwargs))
        return _FakeResponse(self.payload)


def _install_client(monkeypatch: Any, client: _RecordingClient) -> None:
    monkeypatch.setattr(miyoushe, "create_community_client", lambda **kwargs: client)


def test_planet_config_uses_game_scoped_luna_endpoints() -> None:
    config = miyoushe.GAME_CONFIG["hyg_cn"]

    assert config["name"] == "星布谷地"
    assert config["act_id"] == "e202611241658231"
    assert config["sign_url"] == "https://api-takumi.mihoyo.com/event/luna/hyg/sign"
    assert config["info_url"] == "https://api-takumi.mihoyo.com/event/luna/hyg/info"
    assert config["extra_headers"]["x-rpc-signgame"] == "hyg"


def test_planet_sign_posts_activity_region_and_uid(monkeypatch: Any) -> None:
    client = _RecordingClient(
        {"retcode": 0, "data": {"award": {"name": "奇物海哨", "cnt": 5}}}
    )
    _install_client(monkeypatch, client)

    result, _ = asyncio.run(
        miyoushe._do_sign(
            COOKIE,
            miyoushe.GAME_CONFIG["hyg_cn"],
            "prod_gf_cn",
            "100000001",
            "测试/星布谷地",
            proxy=None,
            device_id="device-id",
        )
    )

    method, url, kwargs = client.calls[0]
    assert method == "POST"
    assert url == "https://api-takumi.mihoyo.com/event/luna/hyg/sign"
    assert json.loads(kwargs["content"]) == {
        "act_id": "e202611241658231",
        "region": "prod_gf_cn",
        "uid": "100000001",
    }
    assert kwargs["headers"]["x-rpc-signgame"] == "hyg"
    assert result["game"] == "星布谷地"
    assert result["status"] == "成功"
    assert result["reward"] == "奇物海哨x5"


def test_planet_sign_info_uses_hyg_info(monkeypatch: Any) -> None:
    client = _RecordingClient(
        {"retcode": 0, "data": {"is_sign": False, "total_sign_day": 0}}
    )
    _install_client(monkeypatch, client)

    info = asyncio.run(
        miyoushe._fetch_miyoushe_sign_info(
            COOKIE,
            miyoushe.GAME_CONFIG["hyg_cn"],
            "prod_gf_cn",
            "100000001",
            proxy=None,
            device_id="device-id",
        )
    )

    assert info == {"is_sign": False, "total_sign_day": 0}
    method, url, _ = client.calls[0]
    assert method == "GET"
    assert url.startswith("https://api-takumi.mihoyo.com/event/luna/hyg/info?")
    assert "act_id=e202611241658231" in url


def test_planet_reward_reads_hyg_home(monkeypatch: Any) -> None:
    client = _RecordingClient(
        {"retcode": 0, "data": {"awards": [{"name": "奇物海哨", "cnt": 5}]}}
    )
    _install_client(monkeypatch, client)

    reward = asyncio.run(
        miyoushe._fetch_miyoushe_sign_reward(
            COOKIE,
            miyoushe.GAME_CONFIG["hyg_cn"],
            1,
            proxy=None,
            device_id="device-id",
        )
    )

    assert reward == "奇物海哨x5"
    method, url, _ = client.calls[0]
    assert method == "GET"
    assert url.startswith("https://api-takumi.mihoyo.com/event/luna/hyg/home?")
    assert "act_id=e202611241658231" in url
