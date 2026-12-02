#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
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
"""平台注册表：一份凭据对应哪个平台、能签到哪些目标。

平台与目标不是一回事：米游社的一份 Cookie 既签《米游社》也签《云原神》，
塔吉多的一份凭据既签《塔吉多》也签《云异环》。旧实现把「平台显示名、凭据
字段、签到目标」混在 `providers.SignProvider.log_name` 一个字符串上，
页面和 API 只能拿到中文名，既不能翻译也没法表达一对多。这里把三件事拆开：

* `platform_id`——稳定标识（`skland` / `miyoushe` / ...），跨 API、跨前端、
  跨附属插件使用，不随界面语言变；
* `token_field`——账号文件里保存这份凭据的加密字段名；
* `label_key`——词表键，页面只拿键去问宿主，不写死任何语言；
* `targets`——这份凭据能签到哪些目标，一对多如实表达。

注册表由 `providers.PROVIDERS` 派生：providers 只说「怎么签到」，这里只说
「凭据是谁、能签哪儿」，两边都不复制对方的信息。平台运行时能做什么操作
（刷新凭据、短信登录）取决于当前启用了哪些附属插件，由门面的操作注册表
给出，不写在这张静态表里。
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "PLATFORMS",
    "PLATFORMS_BY_ID",
    "PlatformSpec",
    "SignTarget",
    "platform_for_target",
    "platform_for_token_field",
    "resolve_platform_id",
]


@dataclass(frozen=True)
class SignTarget:
    """一个签到目标：一次签到真正落到哪个社区身份上。"""

    target_id: str
    label_key: str


@dataclass(frozen=True)
class PlatformSpec:
    """一个社区平台的静态描述。

    `legacy` 标出「只对拆包前的老用户有意义」的平台：云原神的凭据字段是旧版
    留下的，新用户的米游社 Cookie 本身就签云原神（见 `sign.py` 里把米游社
    凭据填进 `CloudGenshinToken` 的那一步）。这类字段为空不该显示成「未配置」，
    页面对它只做弱提示。
    """

    platform_id: str
    token_field: str
    display_name: str
    label_key: str
    targets: tuple[SignTarget, ...]
    legacy: bool = False

    def target(self, target_id: str) -> SignTarget | None:
        """按目标 id 取目标；没登记时返回 `None`。"""

        return next(
            (item for item in self.targets if item.target_id == target_id), None
        )

    def signs(self, target_id: str) -> bool:
        """判断这份凭据能不能签某个目标。"""

        return self.target(target_id) is not None


# 平台能签到哪些目标。键是新平台必须登记的东西：漏登记会在导入时直接报错，
# 而不是悄悄签不到任何游戏。
_TARGETS: dict[str, tuple[SignTarget, ...]] = {
    "skland": (SignTarget("skland", "panel.target.skland"),),
    # 米游社的 Cookie 既签米游社也签云原神：`sign.py` 每轮把米游社凭据填进
    # `CloudGenshinToken` 再去跑云原神，两份目标共享同一份凭据。
    "miyoushe": (
        SignTarget("miyoushe", "panel.target.miyoushe"),
        SignTarget("cloud_genshin", "panel.target.cloud_genshin"),
    ),
    "cloud_genshin": (SignTarget("cloud_genshin", "panel.target.cloud_genshin"),),
    "kuro": (SignTarget("kuro", "panel.target.kuro"),),
    "taygedo": (
        SignTarget("taygedo", "panel.target.taygedo"),
        SignTarget("cloud_yihuan", "panel.target.cloud_yihuan"),
    ),
}


# 只对老用户有意义的平台：字段为空是常态，不是配置缺失。
_LEGACY: frozenset[str] = frozenset({"cloud_genshin"})


def _targets_for(platform_id: str) -> tuple[SignTarget, ...]:
    """取平台的签到目标；未登记说明注册表漏了一行。"""

    try:
        return _TARGETS[platform_id]
    except KeyError:  # pragma: no cover - 只有新增平台漏登记才会走到
        raise RuntimeError(f"平台注册表缺少「{platform_id}」的签到目标登记") from None


def _build() -> tuple[PlatformSpec, ...]:
    """按 `PROVIDERS` 的顺序派生出平台注册表。"""

    from .providers import PROVIDERS

    return tuple(
        PlatformSpec(
            platform_id=provider.platform_id,
            token_field=provider.token_field,
            display_name=provider.log_name,
            label_key=f"panel.platform.{provider.platform_id}",
            targets=_targets_for(provider.platform_id),
            legacy=provider.platform_id in _LEGACY,
        )
        for provider in PROVIDERS
    )


PLATFORMS: tuple[PlatformSpec, ...] = _build()

PLATFORMS_BY_ID: dict[str, PlatformSpec] = {
    spec.platform_id: spec for spec in PLATFORMS
}


def platform_for_target(target_id: str) -> PlatformSpec | None:
    """按签到目标 id 取能签它的平台；没登记时返回 `None`。

    一个目标可能被多份凭据覆盖（云原神既能被云原神旧字段签，也能被米游社
    Cookie 签），这里按注册表顺序返回第一个，调用方要挑「用户手上有的那份」
    时请自己遍历 `PLATFORMS`。传中文平台名或显示名请用 `resolve_platform_id`。
    """

    key = str(target_id).strip()
    for spec in PLATFORMS:
        if spec.signs(key):
            return spec
    return None


def platform_for_token_field(token_field: str) -> PlatformSpec | None:
    """按凭据字段名取平台；字段没登记时返回 `None`。

    返回 `None` 而不是抛异常：宿主将来多出一个凭据字段时，状态页应该照
    实列出「该平台暂不支持本地校验」，而不是整页 500。
    """

    return next(
        (spec for spec in PLATFORMS if spec.token_field == token_field),
        None,
    )


def resolve_platform_id(value: str) -> str:
    """把平台 id 或旧的平台显示名统一收敛成平台 id。

    旧接口按中文平台名取凭据（便笺插件仍以中文名索引活动目标），新代码一律
    用 id。两种写法都认，调用方不必关心自己手上的是哪一种。
    """

    key = str(value).strip()
    if key in PLATFORMS_BY_ID:
        return key
    for spec in PLATFORMS:
        if spec.display_name == key:
            return spec.platform_id
    raise ValueError(f"未知社区平台：{value}")
