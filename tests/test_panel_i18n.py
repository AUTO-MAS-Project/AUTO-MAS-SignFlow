"""面板用到的词条必须在三种语言里齐全，且占位符一致。"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

signflow = pytest.importorskip("signflow")

PACKAGE = Path(signflow.__file__).resolve().parent
LANGUAGES = ("zh-CN", "en-US", "ja-JP")
LITERAL_KEY = re.compile(r'"(panel\.[A-Za-z0-9_.]+)"')
PLACEHOLDER = re.compile(r"\{(\w+)\}")
DYNAMIC_KEYS = (
    # 面板按游戏 ID 与功能区名字拼键，这些词条不在字面量扫描范围内。
    "panel.game.genshin",
    "panel.game.starrail",
    "panel.game.zzz",
    "panel.game.wuthering",
    "panel.game.arknights",
    "panel.game.endfield",
    "panel.feature.notes",
    "panel.feature.gacha",
    "panel.feature.token",
)


def _catalog(language: str) -> dict[str, str]:
    path = PACKAGE / "i18n" / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _used_keys() -> set[str]:
    script = (PACKAGE / "ui" / "panel.js").read_text(encoding="utf-8")
    return set(LITERAL_KEY.findall(script)) | set(DYNAMIC_KEYS)


def test_every_panel_key_exists_in_all_languages() -> None:
    used = _used_keys()
    assert len(used) > 100, (
        '面板词条扫描失败，检查 ui/panel.js 是否还是 `t(panel, "panel.*")` 写法'
    )
    problems = []
    for language in LANGUAGES:
        catalog = _catalog(language)
        missing = sorted(
            key for key in used if f"plugins.signflow.{key}" not in catalog
        )
        if missing:
            problems.append(f"{language} 缺少：{', '.join(missing)}")
    assert not problems, "；".join(problems)


def test_catalogs_share_the_same_keyset() -> None:
    keysets = {language: set(_catalog(language)) for language in LANGUAGES}
    reference = keysets["zh-CN"]
    for language in LANGUAGES[1:]:
        extra = sorted(keysets[language] - reference)
        missing = sorted(reference - keysets[language])
        assert not extra and not missing, (
            f"{language} 与 zh-CN 不一致：多 {extra}，少 {missing}"
        )


def test_placeholders_match_across_languages() -> None:
    catalogs = {language: _catalog(language) for language in LANGUAGES}
    reference = catalogs["zh-CN"]
    problems = []
    for key, text in reference.items():
        expected = set(PLACEHOLDER.findall(text))
        for language in LANGUAGES[1:]:
            actual = set(PLACEHOLDER.findall(catalogs[language].get(key, "")))
            if actual != expected:
                problems.append(
                    f"{key}（{language}）占位符 {sorted(actual)} != {sorted(expected)}"
                )
    assert not problems, "；".join(problems)
