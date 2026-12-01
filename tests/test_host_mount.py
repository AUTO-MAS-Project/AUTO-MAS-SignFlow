"""插件整页 UI 必须能被宿主 ``MountedFrontend`` 装载并通过规范地址取到。

宿主只认包内 ``ui/manifest.json``（``app/plugin/frontend.py::MountedFrontend``）；
插件仓自带页面时若漏了清单，宿主会静默降级到声明式表单，用户看到的是空页。
这里直接调用宿主的装载与资源分发逻辑，避免两边契约漂移。
"""

from __future__ import annotations

from pathlib import Path

import pytest

signflow = pytest.importorskip("signflow")

frontend = pytest.importorskip("app.plugin.frontend")
calls = pytest.importorskip("app.plugin.calls")

MountedFrontend = frontend.MountedFrontend
CallGate = calls.CallGate


def _package_dir() -> Path:
    return Path(signflow.__file__).resolve().parent


def test_manifest_loads_without_diagnostics() -> None:
    mounted = MountedFrontend.load(_package_dir(), "signflow", None, None, CallGate())

    assert mounted is not None
    assert mounted.diagnostics == []
    assert mounted.revision
    assert {"index.html", "app.js", "app.css"} <= set(mounted._assets)
    assert [binding.surface for binding in mounted.bindings] == ["settings", "tools"]


def test_page_served_at_canonical_url() -> None:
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

    path = f"{prefix}/ui/{revision}/index.html"
    response = mounted.asset_response(
        revision=revision, asset="index.html", prefix=prefix, request=request_for(path)
    )

    assert response.status_code == 200
    # 宿主页面的 CSP 只放行 ui/ 下的同源脚本，内联 <script> 会被整段拦掉，
    # 因此页面必须把逻辑放在外部 app.js 里引用。
    assert b"<script>" not in response.body
    assert b'<script src="./app.js">' in response.body
    script_path = f"{prefix}/ui/{revision}/app.js"
    script = mounted.asset_response(
        revision=revision, asset="app.js", prefix=prefix, request=request_for(script_path)
    )
    assert script.status_code == 200
    assert b"connectPanel" in script.body
    assert mounted.asset_response(
        revision="stale", asset="index.html", prefix=prefix, request=request_for(path)
    ).status_code == 404
