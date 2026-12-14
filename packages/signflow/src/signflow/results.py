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

"""签到结果归一化。

本文件取自 AUTO-MAS 本体 `app/tools/common/community/results.py`
的森空岛归一化部分（AGPL-3.0-or-later），随 SignFlow 一同分发：宿主没有
经 SDK 暴露结果归一化，而签到协议只返回平台原始结构，必须由调用方翻成
签到结果字段。
"""

from __future__ import annotations

from collections.abc import Mapping

SKLAND_GAME_MAPPING = {
    "arknights": "明日方舟",
    "endfield": "终末地",
}


def _skland_game_has_no_roles(game_result: Mapping[str, object]) -> bool:
    """判断某个游戏是不是「查询成功但没有任何角色」。

    只有总计为 0（或缺省）且成功/重复/失败、失败原因全空时才算空结果。协议侧
    任何错误都会写进「失败」，这里不能把它吞成「跳过」。
    """

    if game_result.get("总计") not in (0, None):
        return False
    if game_result.get("失败原因"):
        return False
    return not any(game_result.get(key) for key in ("成功", "重复", "失败"))


def build_skland_sign_results(
    raw_result: object,
    *,
    account_name: str,
    account_uid: str,
) -> list[dict[str, object]]:
    """将森空岛返回值归一化为游戏社区签到结果。"""
    results: list[dict[str, object]] = []
    status_mapping = {
        "成功": "成功",
        "重复": "已签到",
        "失败": "失败",
    }

    if not isinstance(raw_result, dict):
        return [
            {
                "account": f"{account_name}/森空岛",
                "account_uid": account_uid,
                "game": "森空岛",
                "platform": "森空岛",
                "status": "失败",
                "reward": "",
                "reason": "森空岛未返回可识别的签到结果",
            }
        ]

    if any(game_key in raw_result for game_key in SKLAND_GAME_MAPPING):
        for game_key, game_name in SKLAND_GAME_MAPPING.items():
            if game_key not in raw_result:
                # 单游戏模式只查了一个游戏，另一个游戏压根没请求：不能当成空结果补「跳过」。
                continue
            game_result = raw_result.get(game_key, {})
            if not isinstance(game_result, dict):
                results.append(
                    {
                        "account": f"{account_name}/森空岛",
                        "account_uid": account_uid,
                        "game": game_name,
                        "platform": "森空岛",
                        "status": "失败",
                        "reward": "",
                        "reason": f"{game_name}角色列表响应格式无效",
                    }
                )
                continue
            reward_map = game_result.get("奖励") or {}
            if not isinstance(reward_map, dict):
                reward_map = {}
            failure_reasons = game_result.get("失败原因") or {}
            if not isinstance(failure_reasons, dict):
                failure_reasons = {}
            failures = game_result.get("失败", [])
            if game_result.get("总计") == 0 and failures:
                reason = str(failures[0])
                results.append(
                    {
                        "account": f"{account_name}/森空岛",
                        "account_uid": account_uid,
                        "game": game_name,
                        "platform": "森空岛",
                        "status": "失败",
                        "reward": "",
                        "reason": reason,
                    }
                )
                continue
            if _skland_game_has_no_roles(game_result):
                # 查询成功、只是这个游戏没有绑定角色（或已被开关挡住）：这是「跳过」，
                # 不能让平台汇总补一条「未获取到可签到角色」的假失败。
                results.append(
                    {
                        "account": f"{account_name}/{game_name}",
                        "account_uid": account_uid,
                        "game": game_name,
                        "platform": "森空岛",
                        "status": "跳过",
                        "reward": "",
                        "reason": "没有可签到的角色（未绑定或该游戏已关闭）",
                        # 查询成功、确认没角色：本条不该否决同平台其它成功项。
                        "_no_roles": True,
                    }
                )
                continue
            for source_status, status in status_mapping.items():
                for item in game_result.get(source_status, []):
                    account_label = item if isinstance(item, str) else str(item)
                    reward = str(reward_map.get(account_label) or "")
                    results.append(
                        {
                            "account": account_label,
                            "account_uid": account_uid,
                            "game": game_name,
                            "platform": "森空岛",
                            "status": status,
                            "reward": reward,
                            "reason": str(
                                failure_reasons.get(account_label) or "签到失败"
                            )
                            if status == "失败"
                            else "",
                        }
                    )
        return results

    failures = raw_result.get("失败", [])
    reason = str(failures[0]) if failures else "未返回可识别的签到结果"
    return [
        {
            "account": f"{account_name}/森空岛",
            "account_uid": account_uid,
            "game": "森空岛",
            "platform": "森空岛",
            "status": "失败",
            "reward": "",
            "reason": reason,
        }
    ]


def merge_community_sign_result(
    game_result: Mapping[str, object],
    community_result: Mapping[str, object],
    *,
    include_reward: bool = True,
) -> dict[str, object]:
    """合并同一账号的游戏签到和社区打卡，失败与奖励均不能被覆盖。"""
    result = dict(game_result)
    signed_statuses = {"成功", "已签到"}
    game_status = str(game_result.get("status") or "失败")
    community_status = str(community_result.get("status") or "失败")
    if game_status in signed_statuses and community_status in signed_statuses:
        result["status"] = (
            "成功" if "成功" in (game_status, community_status) else "已签到"
        )
    else:
        reasons = [
            str(
                game_result.get("reason")
                or ("游戏签到失败" if game_status not in signed_statuses else "")
            ).strip()
        ]
        if community_status not in signed_statuses:
            reason = str(community_result.get("reason") or "签到失败")
            reasons.append(f"社区打卡：{reason}")
            if game_status in signed_statuses:
                reasons.insert(0, "游戏签到已完成")
                result["status"] = community_status
        else:
            reasons.append("社区打卡已完成")
        result["reason"] = "；".join(reason for reason in reasons if reason)
        result.pop("_completed", None)
    if include_reward:
        result["reward"] = "、".join(
            str(reward)
            for reward in (game_result.get("reward"), community_result.get("reward"))
            if reward
        )
    return result
