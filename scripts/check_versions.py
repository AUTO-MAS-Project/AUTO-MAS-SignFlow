"""检查四个插件包的版本号是否 lockstep 一致，并可选核对发布标签。

用法：
    python scripts/check_versions.py
    python scripts/check_versions.py --tag v0.1.1

四包同版本发布是约定，但版本号写在四个 `pyproject.toml` 里，靠人改容易漏。
CI 在 lint 作业里跑本脚本；发布工作流里再带 `--tag` 复核标签与版本号。
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = (
    "signflow",
    "signflow-notes",
    "signflow-gacha",
    "signflow-token",
)


def _project_version(package: str) -> str:
    """读一个包的 `[project].version`；缺失时直接报错。"""

    path = ROOT / "packages" / package / "pyproject.toml"
    if not path.is_file():
        raise SystemExit(f"找不到 {path.relative_to(ROOT)}")
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version:
        raise SystemExit(f"{path.relative_to(ROOT)} 缺少 [project].version")
    return version


def main() -> int:
    """返回 0 表示一致；不一致时打印差异并以 1 退出。"""

    parser = argparse.ArgumentParser(description="检查四包版本号是否一致")
    parser.add_argument(
        "--tag",
        default="",
        help="可选：发布标签（如 v0.1.1），要求与包版本一致",
    )
    args = parser.parse_args()

    versions = {package: _project_version(package) for package in PACKAGES}
    for package, version in versions.items():
        print(f"{package:16} {version}")

    distinct = set(versions.values())
    if len(distinct) != 1:
        print("\n版本号不一致：四包必须同版本发布。", file=sys.stderr)
        return 1

    version = distinct.pop()
    if args.tag:
        expected = f"v{version}"
        if args.tag != expected:
            print(
                f"\n标签 {args.tag} 与包版本 {version} 不匹配（应为 {expected}）。",
                file=sys.stderr,
            )
            return 1
        print(f"\n标签 {args.tag} 与四包版本一致。")
    else:
        print(f"\n四包版本一致：{version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
