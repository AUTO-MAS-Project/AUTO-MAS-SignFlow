"""签到结果为空时必须说清原因。

旧版在「账号没填凭据」时仍然回「签到完成：成功 0，已签到 0，失败 0」，
用户看到的是成功文案，实际什么都没做，于是以为签到正常跑过了。
"""

from __future__ import annotations

import asyncio

from auto_mas_core import Plugin, PluginError
from signflow.api import SignRunIn, run_sign_in


class _Account:
    """账号投影替身：只需要 `_account_out` 读取的那几个字段。"""

    def __init__(self, *, uid: str, enabled: bool = True, tokens=None):
        self.uid = uid
        self.name = uid
        self.enabled = enabled
        self.last_signed_on = ""
        self.tokens = tokens or {}


class _Facade:
    """核心插件的账号门面替身。"""

    def __init__(self, accounts):
        self._accounts = list(accounts)

    def accounts(self):
        """同步返回账号列表，与真实门面一致。"""

        return list(self._accounts)


class _Services:
    """按服务名分发：core 给门面，sign 给一轮空结果。"""

    def __init__(self, accounts=(), *, core=True, results=()):
        self._accounts = list(accounts)
        self._core = core
        self._results = list(results)

    def require(self, name: str):
        """返回宿主会给出的可调用对象。"""

        if name == "signflow.community":
            if not self._core:
                raise PluginError("服务未注册: signflow.community")
            return lambda: _Facade(self._accounts)
        if name == "signflow.sign":
            if not self._core:
                raise PluginError("服务未注册: signflow.sign")

            async def run(force: bool = False):
                return list(self._results)

            return run
        raise PluginError(f"服务未注册: {name}")


def _patch(monkeypatch, services):
    """替换 SDK 单例上的服务解析器。"""

    monkeypatch.setattr(Plugin, "services", services, raising=False)


def _run(monkeypatch, services, *, force: bool = False):
    """跑端点并返回结果对象。"""

    _patch(monkeypatch, services)
    return asyncio.run(run_sign_in(SignRunIn(force=force)))


def test_missing_credentials_explains_why_nothing_ran(monkeypatch):
    """账号一个凭据都没填时，提示去填凭据而不是回「签到完成」。"""

    result = _run(
        monkeypatch,
        _Services([_Account(uid="a"), _Account(uid="b")]),
    )

    assert result.code == 200
    assert result.message == (
        "签到没有执行：2 个启用的账号都没有填凭据，请先在插件设置页填写"
    )
    assert result.results == []


def test_without_accounts_it_asks_to_create_one(monkeypatch):
    """一个账号都没有时引导用户先新建账号。"""

    result = _run(monkeypatch, _Services([]))

    assert "还没有添加账号" in result.message


def test_all_accounts_disabled_is_reported(monkeypatch):
    """账号都被停用时点名「没有启用」，避免用户以为凭据有问题。"""

    result = _run(
        monkeypatch,
        _Services([_Account(uid="a", enabled=False), _Account(uid="b", enabled=False)]),
    )

    assert result.message == "签到没有执行：2 个账号都没有启用"


def test_everything_already_signed_points_at_the_force_switch(monkeypatch):
    """今日都签过时提示可以强制重跑。"""

    result = _run(
        monkeypatch,
        _Services([_Account(uid="a", tokens={"SklandToken": "cookie"})]),
    )

    assert result.message == (
        "签到没有执行：1 个账号今日都已签到或已尝试过（失败也算一次），"
        "要重跑请勾选「强制签到」"
    )


def test_force_run_without_results_stops_pointing_at_the_force_switch(monkeypatch):
    """用户已经勾了强制签到，再让他勾一次只会显得莫名其妙。"""

    result = _run(
        monkeypatch,
        _Services([_Account(uid="a", tokens={"SklandToken": "cookie"})]),
        force=True,
    )

    assert result.message == (
        "签到没有执行：1 个账号强制重跑后仍然没有任何结果，"
        "凭据可能已失效，请重新获取后再试"
    )
    assert "勾选" not in result.message


def test_whitespace_token_does_not_count_as_configured(monkeypatch):
    """只填了空格等于没填：页面与签到必须用同一套判断。"""

    result = _run(
        monkeypatch,
        _Services([_Account(uid="a", tokens={"SklandToken": "   "})]),
    )

    assert "都没有填凭据" in result.message


def test_unexpected_statuses_are_counted_separately(monkeypatch):
    """跳过、风控这类状态既不算成功也不算失败，得单独说明。"""

    results = [
        {"status": "成功", "account": "a", "platform": "森空岛"},
        {"status": "跳过", "account": "b", "platform": "云原神"},
    ]
    result = _run(
        monkeypatch,
        _Services(
            [_Account(uid="a", tokens={"SklandToken": "cookie"})], results=results
        ),
    )

    assert result.message == "签到完成：成功 1，已签到 0，失败 0，其它 1"


def test_missing_core_plugin_reports_the_service_name(monkeypatch):
    """核心插件未启用时沿用原有文案，不再假装签到完成。"""

    result = _run(monkeypatch, _Services(core=False))

    assert result.code == 400
    assert result.message == "游戏社区核心插件未启用"


def test_real_results_keep_the_summary_message(monkeypatch):
    """有结果时仍然是原来的计数文案。"""

    results = [
        {"status": "成功", "account": "a", "platform": "森空岛"},
        {"status": "已签到", "account": "b", "platform": "森空岛"},
    ]
    result = _run(
        monkeypatch,
        _Services(
            [_Account(uid="a", tokens={"SklandToken": "cookie"})], results=results
        ),
    )

    assert result.message == "签到完成：成功 1，已签到 1，失败 0"
    assert (result.signed, result.skipped, result.failed) == (1, 1, 0)
