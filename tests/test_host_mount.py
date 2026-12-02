"""插件整页面板必须能被宿主 MountedFrontend 装载并通过规范地址取到。

宿主只认包内 ui/manifest.json（app/plugin/frontend.py::MountedFrontend）；
插件仓自带面板时若漏了清单或入口后缀不对，宿主会静默降级到声明式表单，用户看到的是空页。
AUTO-MAS#2312 起 web 面板改成宿主原生 Vue 组件（panelApi=2，入口 .js），
这里按宿主实现探测版本：老宿主跳过，新宿主按新契约逐条校验。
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


def _require_vue_panel_support() -> None:
    """本机宿主是否已切到 panelApi=2 的原生 Vue 面板。

    老宿主把 web 入口写死成 .html，新的 settings.js 会被判成「入口不可用」，
    因此只在支持新契约的宿主上断言；老宿主跳过而不假装通过。
    """

    source = inspect.getsource(MountedFrontend._read_pages)
    if "panelApi != 2" not in source:
        pytest.skip("本机宿主早于 AUTO-MAS#2312，仍是 panelApi=1 的 HTML 整页")


def _request_for(path: str):
    from starlette.requests import Request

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


def test_manifest_loads_without_diagnostics() -> None:
    _require_vue_panel_support()
    mounted = MountedFrontend.load(_package_dir(), "signflow", None, None, CallGate())

    assert mounted is not None
    assert mounted.diagnostics == []
    assert mounted.revision
    # 面板脚本与样式必须打进包，宿主按清单逐项取；清单本身只用来解析，不作为资源分发
    assert {"settings.js", "settings.css"} <= set(mounted._assets)
    assert "manifest.json" not in mounted._assets
    assert [binding.surface for binding in mounted.bindings] == ["settings", "tools"]
    artifact = mounted.pages["settings"]["web"]
    assert artifact.entry == "settings.js"
    assert artifact.panelApi == 2
    assert list(artifact.styles) == ["settings.css"]


def test_panel_assets_served_at_canonical_url() -> None:
    _require_vue_panel_support()
    mounted = MountedFrontend.load(_package_dir(), "signflow", None, None, CallGate())
    prefix = "/api/plugin/signflow"
    revision = mounted.revision

    script_path = f"{prefix}/ui/{revision}/settings.js"
    script = mounted.asset_response(
        revision=revision,
        asset="settings.js",
        prefix=prefix,
        request=_request_for(script_path),
    )
    assert script.status_code == 200
    # 宿主用 classic script 加载后读这个全局，缺了就会回退内置表单
    assert b"__AUTO_MAS_PLUGIN_MODULE__" in script.body

    style_path = f"{prefix}/ui/{revision}/settings.css"
    style = mounted.asset_response(
        revision=revision,
        asset="settings.css",
        prefix=prefix,
        request=_request_for(style_path),
    )
    assert style.status_code == 200

    stale = mounted.asset_response(
        revision="stale",
        asset="settings.js",
        prefix=prefix,
        request=_request_for(f"{prefix}/ui/stale/settings.js"),
    )
    assert stale.status_code == 404
