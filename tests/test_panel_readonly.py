"""旧整页在只读入口下必须挡住写操作。

宿主把同一个页面既挂在「插件设置」下，也挂在「工具」页签下；工具页给的
编辑器恒 `locked: true`，前端会直接拒掉 PATCH（返回 `read_only`，请求根本
不发出去）。页面若不禁用保存按钮，用户填完凭据点保存只会看到英文错误码，
凭据一个字都没落盘，于是「填了 token 却签不了到」。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

UI = (
    Path(__file__).resolve().parent.parent
    / "packages"
    / "signflow"
    / "src"
    / "signflow"
    / "ui"
)


def _script() -> str:
    """读取旧整页脚本源码。"""

    return (UI / "app.js").read_text(encoding="utf-8")


def _node() -> str:
    """找 Node 可执行文件；找不到就跳过语法检查。"""

    found = shutil.which("node")
    if found:
        return found
    for candidate in (
        Path(r"C:\Program Files\nodejs\node.exe"),
        Path(r"C:\Program Files (x86)\nodejs\node.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    pytest.skip("本机没有 Node，跳过语法检查")


def test_script_is_valid_javascript():
    """面板脚本至少要是合法的 JavaScript。"""

    subprocess.run(
        [_node(), "--check", str(UI / "app.js")], check=True, capture_output=True
    )


def test_page_reads_the_entry_state():
    """页面必须问宿主自己是哪个入口、能不能写，并跟随状态变化。"""

    source = _script()

    assert "panel.getContext" in source
    assert "panel.onStateChange" in source
    assert "state.locked" in source


def test_write_actions_are_blocked_in_read_only_entries():
    """只读入口下保存、删除、新建、清除凭据都必须先挡一道。"""

    assert _script().count("if (state.locked) return toast(READONLY_HINT, true);") == 4


def test_state_probe_fails_closed():
    """问不到宿主状态时按只读处理，不能默认给一个能写的界面。"""

    source = _script()

    assert "applyPanelState({ locked: true })" in source
    assert "applyPanelState({ locked: false })" not in source


def test_saved_credentials_can_be_cleared():
    """已保存的凭据必须能在页面上清掉，否则填错一次只能删账号。"""

    source = _script()

    assert "acc-clear" in source
    assert 'tokens[field] = ""' in source


def test_dangerous_actions_do_not_use_window_confirm():
    """沙箱 iframe 里 window.confirm 恒返回 false，用它等于按钮点了没反应。"""

    source = _script()

    assert "confirm(" not in source
    assert "armConfirm" in source


def test_read_only_hint_is_rendered_in_the_page():
    """页面里要有放提示的容器，否则用户看不到「去哪里填」。"""

    html = (UI / "index.html").read_text(encoding="utf-8")

    assert 'id="readonly-notice"' in html
    assert "readonly" in (UI / "app.css").read_text(encoding="utf-8")


def test_error_codes_are_turned_into_actionable_text():
    """宿主只回错误码，页面得翻成能照着做的中文。"""

    source = _script()

    assert "const ERROR_TEXT" in source
    assert "read_only:" in source
    assert "describeError" in source
    assert "toast(error.message, true)" not in source


def test_failed_sms_send_is_not_reported_as_success():
    """验证码没发出去时必须报错，否则用户会一直等一条不会来的短信。"""

    assert "!sent.sent" in _script()
