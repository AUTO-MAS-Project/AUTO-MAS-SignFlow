"""面板清单与面板脚本必须自洽，且宿主切到 panelApi=2 后能直接吃下。

这些断言不依赖宿主实现，纯查包内产物：清单指向的文件是否存在、脚本是否按宿主
hostRuntime 的约定导出组件、脚本里的文案键是否都能在三份词表里查到。
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

signflow = pytest.importorskip("signflow")

PACKAGE = Path(signflow.__file__).resolve().parent
UI = PACKAGE / "ui"
LOCALES = ("zh-CN", "en-US", "ja-JP")
PLATFORM_NAMES = ("森空岛", "米游社", "云原神", "库街区", "塔吉多", "云异环")


def _manifest() -> dict:
    return json.loads((UI / "manifest.json").read_text(encoding="utf-8"))


def _script() -> str:
    return (UI / "settings.js").read_text(encoding="utf-8")


def _catalog(locale: str) -> dict[str, str]:
    path = PACKAGE / "i18n" / f"{locale}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifest_declares_native_vue_panel() -> None:
    manifest = _manifest()

    assert manifest["manifestVersion"] == 1
    web = manifest["pages"]["settings"]["web"]
    assert web["panelApi"] == 2
    assert web["entry"] == "settings.js"
    assert web["styles"] == ["settings.css"]
    assert [item["surface"] for item in manifest["bindings"]] == ["settings", "tools"]


def test_manifest_assets_are_packaged() -> None:
    manifest = _manifest()
    web = manifest["pages"]["settings"]["web"]
    assets = [web["entry"], *web["styles"], "manifest.json"]

    for name in assets:
        path = UI / name
        assert path.is_file(), name
        assert path.stat().st_size > 0, name
    # package-data 里要带上 ui/*，否则 wheel 里只剩 Python
    pyproject = (PACKAGE.parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert 'signflow = ["py.typed", "i18n/*.json", "ui/*"]' in pyproject


def test_script_exports_component_for_host_runtime() -> None:
    script = _script()

    # 宿主按 classic script 注入，onload 后读这个全局再解包 default
    assert "globalThis.__AUTO_MAS_PLUGIN_MODULE__" in script
    assert "defineComponent" in script
    # runtime-only 的 Vue 里没有模板编译器，脚本不能靠 template 字符串渲染
    assert "template:" not in script


def test_script_carries_no_platform_literals() -> None:
    script = _script()

    for name in PLATFORM_NAMES:
        assert name not in script, name
    # 面板只经 panel.request 走插件自己的接口，不直连上游
    assert "http://" not in script
    assert "https://" not in script


def test_panel_translation_keys_exist() -> None:
    script = _script()
    keys = {
        match
        for match in re.findall(r'\bt\("(panel\.[A-Za-z0-9_.]+)"', script)
        if not match.endswith(".")
    }

    assert keys
    for locale in LOCALES:
        catalog = _catalog(locale)
        missing = sorted(
            key for key in keys if f"plugins.signflow.{key}" not in catalog
        )
        assert missing == [], f"{locale} 缺少面板文案：{missing}"


def _node() -> str | None:
    found = shutil.which("node")
    if found:
        return found
    # Windows 上的安装包不一定把 node 写进 PATH（本机就是）
    fallback = Path(r"C:\Program Files\nodejs\node.exe")
    return str(fallback) if fallback.is_file() else None


def test_script_is_valid_javascript() -> None:
    node = _node()
    if node is None:
        pytest.skip("本机没有 node，跳过语法检查")

    # 宿主用 <script src> 加载，语法错误只会在浏览器里炸成白屏
    result = subprocess.run(
        [node, "--check", str(UI / "settings.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_dynamic_panel_labels_are_complete() -> None:
    script = _script()
    # 状态文案是按后端中文串拼键取的，正则抓不到，这里单独钉住这五个
    states = {"ok", "already", "skipped", "risked", "unknown"}
    assert set(re.findall(r'id: "(?P<id>[a-z]+)", color:', script)) == states

    for locale in LOCALES:
        catalog = _catalog(locale)
        for name in sorted(states):
            assert f"plugins.signflow.panel.state.sign.{name}" in catalog, name


def test_catalogs_share_the_same_keyset() -> None:
    reference = set(_catalog(LOCALES[0]))
    for locale in LOCALES[1:]:
        catalog = _catalog(locale)
        assert set(catalog) == reference, sorted(set(catalog) ^ reference)


def test_feature_labels_cover_metadata_features() -> None:
    from signflow.metadata import feature_names

    for locale in LOCALES:
        catalog = _catalog(locale)
        for name in feature_names():
            assert f"plugins.signflow.panel.feature.{name}" in catalog, name


def test_legacy_page_is_still_served_but_not_referenced() -> None:
    # 决策：0.1.1 保留旧整页与 /page（外部可能已收藏），0.1.2 再删
    assert (UI / "index.html").is_file()
    assert (UI / "app.js").is_file()
    assert (UI / "app.css").is_file()
    assert "index.html" not in json.dumps(_manifest())
