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

"""平台协议契约探针：平台实现已在插件内，入口函数不能被改名或删掉。"""

from __future__ import annotations

import pytest
from signflow import providers
from signflow.protocols import cloud_genshin, kuro, miyoushe, skland, taygedo


def test_local_protocols_expose_sign_entrypoints() -> None:
    assert callable(skland.skland_sign_in)
    assert callable(miyoushe.miyoushe_sign_in)
    assert callable(miyoushe.merge_miyoushe_cookie_update)
    assert callable(kuro.kuro_sign_in)
    assert callable(taygedo.sign_taygedo)
    assert callable(taygedo.parse_taygedo_credential)
    assert callable(taygedo.serialize_taygedo_credential)
    assert callable(taygedo.validate_taygedo_credential)
    assert callable(cloud_genshin.cloud_genshin_sign_in)


def test_protocols_no_longer_import_host_modules() -> None:
    """平台实现必须自包含；再出现 app.* 依赖说明移植漏了。"""

    import inspect

    for module in (skland, miyoushe, kuro, taygedo, cloud_genshin):
        source = inspect.getsource(module)
        assert "from app." not in source
        assert "import app." not in source


@pytest.mark.parametrize(
    "module_name",
    ["skland", "miyoushe", "miyoushe_qr", "kuro", "taygedo", "cloud_genshin"],
)
def test_registry_covers_every_platform_module(module_name: str) -> None:
    import importlib

    module = importlib.import_module(f"signflow.protocols.{module_name}")
    assert module.__name__.startswith("signflow.protocols.")


def test_registry_token_fields() -> None:
    assert set(providers.PROVIDERS_BY_TOKEN_FIELD) == {
        "SklandToken",
        "MiyousheToken",
        "CloudGenshinToken",
        "KuroToken",
        "TaygedoToken",
    }
