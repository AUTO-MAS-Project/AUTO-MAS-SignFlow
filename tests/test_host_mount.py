"""插件面板必须能被目标宿主的 ``MountedFrontend`` 按 panelApi 2 装载。

宿主只认包内 ``ui/manifest.json``；这里直接调用宿主的装载与资源分发逻辑，
避免两边契约漂移。旧宿主（panelApi 1）不满足本测试的前置条件，直接跳过。
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

signflow = pytest.importorskip("signflow")

frontend = pytest.importorskip("app.plugin.frontend")
calls = pytest.importorskip("app.plugin.calls")

MountedFrontend = frontend.MountedFrontend
CallGate = calls.CallGate


def _package_dir() -> Path:
    return Path(signflow.__file__).resolve().parent


def _require_v2_panel_support() -> None:
    """只在已切到 panelApi 2 的宿主上跑挂载断言。"""

    source = inspect.getsource(MountedFrontend._read_pages)
    if "panelApi != 2" not in source:
        pytest.skip("宿主仍使用 panelApi=1 的 HTML 面板，无法验证 v2 挂载")


def test_manifest_loads_without_diagnostics() -> None:
    _require_v2_panel_support()
    mounted = MountedFrontend.load(_package_dir(), "signflow", None, None, CallGate())

    assert mounted is not None
    assert mounted.diagnostics == []
    assert mounted.revision
    assert "settings" in mounted.pages
    assert {"panel.js", "panel.css"} <= set(mounted._assets)
    assert [binding.surface for binding in mounted.bindings] == ["settings", "tools"]


def test_page_served_at_canonical_url() -> None:
    _require_v2_panel_support()
    from starlette.requests import Request

    mounted = MountedFrontend.load(_package_dir(), "signflow", None, None, CallGate())
    prefix = "/api/plugin/signflow"
    revision = mounted.revision

    def request_for(path: str) -> Request:
        return Request(
            {
                "type": "http",
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "server": ("127.0.0.1", 36164),
                "client": ("127.0.0.1", 1234),
                "path": path,
                "raw_path": path.encode(),
                "query_string": b"",
                "headers": [],
            }
        )

    script_path = f"{prefix}/ui/{revision}/panel.js"
    script = mounted.asset_response(
        revision=revision,
        asset="panel.js",
        prefix=prefix,
        request=request_for(script_path),
    )
    assert script.status_code == 200
    assert b"__AUTO_MAS_PLUGIN_MODULE__" in script.body
    assert b"panel.request" in script.body

    style_path = f"{prefix}/ui/{revision}/panel.css"
    style = mounted.asset_response(
        revision=revision,
        asset="panel.css",
        prefix=prefix,
        request=request_for(style_path),
    )
    assert style.status_code == 200
    assert b".signflow-panel" in style.body

    assert (
        mounted.asset_response(
            revision="stale",
            asset="panel.js",
            prefix=prefix,
            request=request_for(script_path),
        ).status_code
        == 404
    )
