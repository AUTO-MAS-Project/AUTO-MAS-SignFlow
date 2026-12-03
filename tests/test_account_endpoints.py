"""账号写入接口出错时必须让客户端看得见。

`AccountOut` 只是个视图模型，不带 `code/status/message`。之前新建与修改
账号直接把 `code=400` 塞进它，pydantic 默认忽略多余字段，于是「凭据字段名
不合法」「账号不存在」都变成 HTTP 200 的空账号，页面照样提示「已保存」。
"""

from __future__ import annotations

import asyncio

import pytest
from auto_mas_core import Plugin, PluginError
from signflow import api
from signflow.api import (
    AccountCreateIn,
    AccountResultOut,
    AccountUpdateIn,
    create_account,
    update_account,
)


class _Account:
    """账号投影替身：只需要 `_account_out` 读取的那几个字段。"""

    def __init__(self, *, uid: str, name: str = "账号", tokens=None):
        self.uid = uid
        self.name = name
        self.enabled = True
        self.last_signed_on = ""
        self.tokens = tokens or {}


class _Facade:
    """账号门面替身：update_account 可以按需抛 ValueError。"""

    def __init__(self, *, account=None, error: str = ""):
        self._account = account or _Account(uid="acc-1")
        self._error = error

    def create_account(self, name: str = ""):
        """新建返回预置账号。"""

        return self._account

    def update_account(self, account_uid: str, **kwargs):
        """按配置抛错或返回预置账号。"""

        if self._error:
            raise ValueError(self._error)
        return self._account


class _Services:
    """按服务名给出门面，核心插件可缺。"""

    def __init__(self, facade=None):
        self._facade = facade

    def require(self, name: str):
        """返回宿主会给出的可调用对象。"""

        if name != "signflow.community" or self._facade is None:
            raise PluginError(f"服务未注册: {name}")
        return lambda: self._facade


def _patch(monkeypatch, facade):
    """替换 SDK 单例上的服务解析器。"""

    monkeypatch.setattr(Plugin, "services", _Services(facade), raising=False)


def test_update_unknown_credential_field_reports_an_error(monkeypatch):
    """凭据字段名写错时回 400 并说明是哪个字段。"""

    _patch(monkeypatch, _Facade(error="未知凭据字段：Bogus"))

    result = asyncio.run(
        update_account("acc-1", AccountUpdateIn(tokens={"Bogus": "x"}))
    )

    assert result.code == 400
    assert result.status == "error"
    assert "未知凭据字段：Bogus" in result.message
    assert result.uid == "acc-1"


def test_update_missing_account_reports_an_error(monkeypatch):
    """账号已被删掉时不再回一个空账号冒充成功。"""

    _patch(monkeypatch, _Facade(error="账号不存在"))

    result = asyncio.run(update_account("nope-uid", AccountUpdateIn(name="x")))

    assert result.code == 400
    assert result.message == "账号不存在"


def test_create_account_reports_missing_core_plugin(monkeypatch):
    """核心插件没启用时回 400，而不是空 uid 的成功响应。"""

    _patch(monkeypatch, None)

    result = asyncio.run(create_account(AccountCreateIn()))

    assert result.code == 400
    assert result.message
    assert result.uid == ""


def test_create_account_returns_the_new_uid(monkeypatch):
    """成功时保留 `uid` 字段，旧页面照旧直接读它。"""

    facade = _Facade(account=_Account(uid="acc-9", tokens={"SklandToken": "t"}))

    _patch(monkeypatch, facade)

    result = asyncio.run(create_account(AccountCreateIn(name="新账号")))

    assert result.code == 200
    assert result.uid == "acc-9"
    assert result.configured == ["SklandToken"]


@pytest.mark.parametrize(
    ("route_path", "method"),
    [
        ("/api/plugin/signflow/accounts", "POST"),
        ("/api/plugin/signflow/accounts/{account_uid}", "PATCH"),
    ],
)
def test_write_endpoints_declare_the_result_model(route_path, method):
    """响应模型必须带状态字段，否则错误会被 pydantic 吞掉。"""

    routes = [
        route
        for route in api.router.routes
        if getattr(route, "path", "") == route_path
        and method in getattr(route, "methods", set())
    ]

    assert len(routes) == 1, route_path
    assert routes[0].response_model is AccountResultOut
