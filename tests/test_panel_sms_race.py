#   SignFlow: AUTO-MAS 游戏社区核心插件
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
"""用 Node 自带 test runner 跑面板短信登录竞态回归。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

# Windows 安装包默认不把 node 加进 PATH；只靠 shutil.which 会让这条回归在
# 本机静默跳过，等于没测。两个位置都找一遍，实在没有才 skip。
_NODE_CANDIDATES = (
    r"C:\Program Files\nodejs\node.exe",
    r"C:\Program Files (x86)\nodejs\node.exe",
)


def _node() -> str | None:
    found = shutil.which("node")
    if found:
        return found
    for candidate in _NODE_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return None


def test_panel_sms_race() -> None:
    """A 取消后 B 用同一手机号发码时，A 的迟到响应不能覆盖 B 的会话。"""

    node = _node()
    if node is None:
        pytest.skip("需要 Node.js 才能执行面板竞态回归")

    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [node, "--test", str(root / "tests" / "test_panel_sms_race.mjs")],
        cwd=root,
        capture_output=True,
        text=True,
        # 子进程输出按 UTF-8 解：默认走控制台代码页（简中是 GBK），读线程
        # 遇到中文断言信息会直接抛 UnicodeDecodeError，测试却仍是绿的。
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
