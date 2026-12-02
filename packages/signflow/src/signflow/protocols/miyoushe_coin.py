#   SignFlow: AUTO-MAS 游戏社区核心插件
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file incorporates work covered by the following copyright and
#   permission notice:
#
#       nonebot-plugin-mystool Copyright © 2023-2025 Ljzd-PRO
#       https://github.com/Ljzd-PRO/nonebot-plugin-mystool
#
#       Better-MAS-Tools Copyright © 2026 Lance0174 (AGPL-3.0-or-later)
#       https://github.com/Lance0174/Better-MAS-Tools
#
#       MihoyoBBSTools Copyright (c) 2021-2022 Womsxd (MIT License)
#       https://github.com/Womsxd/MihoyoBBSTools

#   This file is part of SignFlow.

"""米游社米游币每日任务（SignFlow 核心签到内的可选阶段）。

米游币任务属于账号级社区任务，不依赖任何游戏角色：按任务中心的实时进度
完成「讨论区签到 / 阅读帖子 / 点赞帖子 / 分享帖子」，再把一条
``game="米游币任务"`` 的结果并入米游社签到结果。

本模块只由 :mod:`signflow.protocols.miyoushe` 在米游社签到流程内调用，
不注册独立 provider、不参与社区签到调度。只输出可展示文案，不记录 Cookie、
响应正文、验证票据或设备指纹。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import secrets
import time
from collections.abc import Mapping

import httpx
from auto_mas_core.host.core import Config
from auto_mas_core.host.utils import format_exception_reason, get_logger

from ..http import create_community_client
from .miyoushe import SALT_DATA, MiyousheSession, prepare_miyoushe_session

logger = get_logger("米游币任务")

_BBS_API = "https://bbs-api.miyoushe.com"
# 无 body 的 GET 使用米游社 App 内置盐；带 body 的请求沿用米游社模块的数据盐。
_BBS_SALT = "9c7b896d7483e9070b27c55f1959c4d5"
_BBS_APP_VERSION = "2.117.0"
_BBS_UA = (
    "okhttp/4.9.3 Mozilla/5.0 (Linux; Android 12; Unspecified Device) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
    f"Chrome/103.0.5060.129 Mobile Safari/537.36 miHoYoBBS/{_BBS_APP_VERSION}"
)

_TASK_LABELS: dict[str, str] = {
    "continuous_sign": "讨论区签到",
    "view_post_0": "阅读帖子",
    "post_up_0": "点赞帖子",
    "share_post_0": "分享帖子",
}
_SIGN_GIDS = ("2", "5", "6", "8")
_MAX_TASK_COUNT = 20

_RESULT_GAME = "米游币任务"
_RESULT_PLATFORM = "米游社"


class VerificationRequired(ValueError):
    """上游要求人机验证；本适配器不自动过验证，交由用户手动处理。"""


def _progress_count(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _positive_threshold(value: object) -> int | None:
    count = _progress_count(value)
    if count is None or count < 1 or count > _MAX_TASK_COUNT:
        return None
    return count


def _extract_definitions(payload: object) -> list:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, Mapping):
        raise ValueError("米游社任务定义格式异常")
    merged: list = []
    for group in ("missions", "more_missions"):
        items = payload.get(group)
        if isinstance(items, list):
            merged.extend(items)
    return merged


def _extract_states(payload: object) -> list:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, Mapping):
        raise ValueError("米游社任务状态格式异常")
    items = payload.get("states")
    if not isinstance(items, list):
        raise ValueError("米游社任务状态格式异常")
    return items


def build_task_plan(definitions: object, states: object) -> dict[str, int]:
    """按任务定义与完成状态计算白名单任务的剩余次数。"""

    definition_items = _extract_definitions(definitions)
    state_items = _extract_states(states)

    progress: dict[str, tuple[int | None, bool]] = {}
    for item in state_items:
        if not isinstance(item, Mapping):
            continue
        key = str(item.get("mission_key") or "")
        if key not in _TASK_LABELS:
            continue
        progress[key] = (
            _progress_count(item.get("happened_times")),
            bool(item.get("is_get_award")),
        )

    plan: dict[str, int] = {}
    for item in definition_items:
        if not isinstance(item, Mapping):
            continue
        key = str(item.get("mission_key") or "")
        if key not in _TASK_LABELS or key in plan:
            continue
        threshold = _positive_threshold(item.get("threshold"))
        if threshold is None:
            continue
        happened, claimed = progress.get(key, (None, False))
        happened = happened or 0
        plan[key] = 0 if claimed else max(0, threshold - happened)
    return plan


def _generate_ds(body: str = "") -> str:
    stamp = str(int(time.time()))
    nonce = str(100001 + secrets.randbelow(100000))
    if body:
        raw = f"salt={SALT_DATA}&t={stamp}&r={nonce}&b={body}&q="
    else:
        raw = f"salt={_BBS_SALT}&t={stamp}&r={nonce}"
    digest = hashlib.md5(raw.encode()).hexdigest()
    return f"{stamp},{nonce},{digest}"


class _BbsClient:
    """一次米游币任务运行使用的米游社 App 端会话。"""

    def __init__(
        self, session: MiyousheSession, *, proxy: str | None = None
    ) -> None:
        self._session = session
        self._cookie = "; ".join(
            f"{key}={value}"
            for key, value in session.cookies.items()
            if key != "login_ticket"
        )
        self._client = create_community_client(
            proxy=proxy if proxy is not None else Config.proxy
        )

    async def __aenter__(self) -> "_BbsClient":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self._client.aclose()

    def _headers(self, body: str) -> dict[str, str]:
        return {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json;charset=utf-8",
            "User-Agent": _BBS_UA,
            "x-rpc-app_version": _BBS_APP_VERSION,
            "x-rpc-client_type": "2",
            "x-rpc-device_id": self._session.device_id,
            "x-rpc-device_model": "Mi 10",
            "x-rpc-device_name": "Xiaomi Mi 10",
            "x-rpc-sys_version": "12",
            "x-rpc-channel": "miyousheluodi",
            "x-rpc-h265-friendly": "true",
            "Referer": "https://app.mihoyo.com",
            "DS": _generate_ds(body),
            "Cookie": self._cookie,
        }

    async def request(
        self,
        path: str,
        *,
        payload: Mapping[str, object] | None = None,
    ) -> Mapping[str, object]:
        body = (
            ""
            if payload is None
            else json.dumps(dict(payload), separators=(",", ":"))
        )
        method = "POST" if payload is not None else "GET"
        try:
            response = await self._client.request(
                method,
                f"{_BBS_API}{path}",
                headers=self._headers(body),
                content=body or None,
                timeout=25.0,
            )
            response.raise_for_status()
            raw = response.json()
        except httpx.HTTPError:
            raise
        except ValueError as error:
            raise ValueError("米游社接口返回非 JSON 内容，疑似被风控") from error

        if not isinstance(raw, Mapping):
            raise ValueError("米游社接口返回格式异常")

        retcode = int(raw.get("retcode") or 0)
        if retcode in (0, 1008):
            data = raw.get("data")
            return data if isinstance(data, Mapping) else {}
        if retcode == 1034:
            raise VerificationRequired("触发米游社人机验证，请在米游社 App 手动完成验证后重试")

        message = str(raw.get("message") or raw.get("msg") or "未知错误")
        raise ValueError(f"米游社接口返回错误（retcode={retcode}）：{message}")


async def _sign_in_forums(client: _BbsClient, count: int) -> None:
    for gid in _SIGN_GIDS[:count]:
        try:
            await client.request("/apihub/app/api/signIn", payload={"gids": gid})
        except VerificationRequired:
            raise
        except ValueError as error:
            logger.info(f"讨论区 {gid} 签到跳过：{error}")
        await asyncio.sleep(random.uniform(0.8, 1.6))


async def _load_posts(client: _BbsClient) -> list[Mapping[str, object]]:
    data = await client.request(
        "/post/api/feeds/posts"
        "?fresh_action=1&gids=2&is_first_initialize=false&last_id="
    )
    posts = []
    for item in data.get("list") or []:
        if not isinstance(item, Mapping):
            continue
        if isinstance(item.get("post"), Mapping) and item["post"].get("post_id"):
            posts.append(item)
    return posts


async def _finish_tasks(client: _BbsClient, remaining: Mapping[str, int]) -> None:
    if not any(
        int(remaining.get(key, 0))
        for key in ("view_post_0", "post_up_0", "share_post_0")
    ):
        return

    posts = await _load_posts(client)

    for index in range(min(int(remaining.get("view_post_0", 0)), len(posts))):
        post_id = posts[index]["post"]["post_id"]
        await client.request(f"/post/api/getPostFull?post_id={post_id}")
        await asyncio.sleep(random.uniform(0.6, 1.2))

    candidates = [item for item in posts if item["post"].get("attitude") == 0]
    for item in candidates[: int(remaining.get("post_up_0", 0))]:
        post_id = item["post"]["post_id"]
        await client.request(
            "/post/api/post/upvote",
            payload={"post_id": post_id, "is_cancel": False},
        )
        await asyncio.sleep(random.uniform(0.9, 1.8))

    share_count = int(remaining.get("share_post_0", 0))
    if share_count > 0 and posts:
        post_id = posts[0]["post"]["post_id"]
        for _ in range(share_count):
            await client.request(
                f"/apihub/api/getShareConf?entity_id={post_id}&entity_type=1"
            )
            await asyncio.sleep(random.uniform(1.0, 2.0))


async def _run_tasks(client: _BbsClient) -> tuple[str, str, str]:
    definitions = await client.request("/apihub/wapi/getMissions?point_sn=myb")
    before = await client.request("/apihub/wapi/getUserMissionsState?point_sn=myb")
    remaining = build_task_plan(definitions, before)

    if not remaining:
        raise ValueError("未获取到米游币任务定义，请稍后重试")

    if not any(remaining.values()):
        return "已签到", "今日米游币任务已完成", ""

    await _sign_in_forums(client, int(remaining.get("continuous_sign", 0)))
    await _finish_tasks(client, remaining)

    after = await client.request("/apihub/wapi/getUserMissionsState?point_sn=myb")
    leftover = build_task_plan(definitions, after)

    before_points = _progress_count(before.get("already_received_points")) or 0
    after_points = _progress_count(after.get("already_received_points")) or 0
    gained = max(0, after_points - before_points)

    unfinished = [label for key, label in _TASK_LABELS.items() if leftover.get(key)]
    if unfinished:
        return "失败", "", "未完成：" + "、".join(unfinished)

    reward = f"新增 {gained} 米游币" if gained else "米游币任务已完成"
    return "成功", reward, ""


def _build_result(
    *,
    account_name: str,
    account_uid: str = "",
    status: str,
    reward: str = "",
    reason: str = "",
) -> dict[str, object]:
    """构造并入米游社签到结果链的单行结果。"""

    return {
        "account": f"{account_name}/米游社",
        "account_uid": account_uid,
        "game": _RESULT_GAME,
        "platform": _RESULT_PLATFORM,
        "status": status,
        "reward": reward,
        "reason": reason,
        "_optional": True,
    }


async def run_miyoushe_coin_tasks(
    cookie: str,
    *,
    account_name: str = "",
    account_uid: str = "",
    proxy: str | None = None,
) -> dict[str, object] | None:
    """执行米游币任务并返回一条可选签到结果。

    凭据不含 stoken（只有 cookie_token）时无法访问任务中心，直接跳过并记录
    日志，不产出失败行，避免影响每天的签到完成判定。
    """

    name = account_name or "米游社"
    try:
        session = prepare_miyoushe_session(cookie)
    except Exception as error:
        reason = format_exception_reason(
            error, stage="米游社凭据解析", include_message=True
        )
        return _build_result(
            account_name=name,
            account_uid=account_uid,
            status="失败",
            reason=reason,
        )

    if not session.capabilities.has_stoken:
        logger.info(f"[{name}] 米游社凭据不含 stoken，跳过米游币任务")
        return None
    if session.capabilities.has_stoken_v2 and not session.capabilities.has_mid:
        return _build_result(
            account_name=name,
            account_uid=account_uid,
            status="失败",
            reason="米游社凭据缺少 mid，无法执行米游币任务",
        )

    logger.info(f"[{name}] 开始米游币任务")

    try:
        async with _BbsClient(session, proxy=proxy) as client:
            status, reward, reason = await _run_tasks(client)
    except VerificationRequired as error:
        logger.warning(f"[{name}] {error}")
        return _build_result(
            account_name=name,
            account_uid=account_uid,
            status="风控",
            reason=str(error),
        )
    except httpx.HTTPError as error:
        reason = format_exception_reason(
            error, stage="米游币任务网络请求", include_message=True
        )
        logger.warning(f"[{name}] {reason}")
        return _build_result(
            account_name=name,
            account_uid=account_uid,
            status="失败",
            reason=reason,
        )
    except ValueError as error:
        logger.warning(f"[{name}] 米游币任务失败: {error}")
        return _build_result(
            account_name=name,
            account_uid=account_uid,
            status="失败",
            reason=str(error),
        )
    except Exception:
        logger.exception(f"[{name}] 米游币任务执行异常")
        return _build_result(
            account_name=name,
            account_uid=account_uid,
            status="失败",
            reason="米游币任务内部异常，详情见日志",
        )

    logger.info(f"[{name}] 米游币任务结束：{status} {reward} {reason}".strip())
    return _build_result(
        account_name=name,
        account_uid=account_uid,
        status=status,
        reward=reward,
        reason=reason,
    )
