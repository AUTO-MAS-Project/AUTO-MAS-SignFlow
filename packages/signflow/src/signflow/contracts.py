#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team

#   This file is part of AUTO-MAS.

#   AUTO-MAS is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.

#   AUTO-MAS is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.

#   You should have received a copy of the GNU Affero General Public License
#   along with AUTO-MAS. If not, see <https://www.gnu.org/licenses/>.

#   Contact: DLmaster_361@163.com


"""签到结果的领域类型（移植自 AUTO-MAS 本体，AGPL-3.0-or-later）。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CommunitySignDetail:
    """保留合并前的任务结果，不包含账号或运行期凭据。"""

    kind: Literal["game", "community"]
    status: str
    reward: str = ""
    reason: str = ""

    @classmethod
    def from_result(
        cls, *, kind: Literal["game", "community"], result: Mapping[str, object]
    ) -> "CommunitySignDetail":
        return cls(
            kind=kind,
            status=str(result.get("status") or "失败"),
            reward=str(result.get("reward") or ""),
            reason=str(result.get("reason") or ""),
        )

    def to_legacy(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "status": self.status,
            "reward": self.reward,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class CommunitySignResult:
    """签到结果的领域表示，同时兼容旧版字典字段。"""

    account: str
    account_uid: str
    game: str
    platform: str
    status: str
    reward: str = ""
    reason: str = ""
    completed: bool = False
    notification_only: bool = False
    details: tuple[CommunitySignDetail, ...] = ()

    @classmethod
    def from_legacy(
        cls,
        item: Mapping[str, object],
        *,
        fallback_account: str = "未知用户",
        fallback_uid: str = "",
    ) -> "CommunitySignResult":
        """从既有结果字典读取领域结果，不改变外部字段语义。"""

        account = str(item.get("account") or fallback_account)
        if account == "未知用户":
            account = fallback_account
        details = []
        raw_details = item.get("details")
        if isinstance(raw_details, list):
            for detail in raw_details:
                if isinstance(detail, dict) and detail.get("kind") in (
                    "game",
                    "community",
                ):
                    details.append(
                        CommunitySignDetail.from_result(
                            kind="game" if detail["kind"] == "game" else "community",
                            result=detail,
                        )
                    )
        return cls(
            account=account,
            account_uid=str(item.get("account_uid") or fallback_uid),
            game=str(item.get("game") or ""),
            platform=str(item.get("platform") or "未知"),
            status=str(item.get("status") or "失败"),
            reward=str(item.get("reward") or ""),
            reason=str(item.get("reason") or ""),
            completed=bool(item.get("_completed")),
            notification_only=bool(item.get("_notification_only")),
            details=tuple(details),
        )

    def to_legacy(self) -> dict[str, object]:
        """转换回旧版签到结果字典，供现有 API 与通知继续消费。"""

        result: dict[str, object] = {
            "account": self.account,
            "account_uid": self.account_uid,
            "game": self.game,
            "platform": self.platform,
            "status": self.status,
            "reward": self.reward,
            "reason": self.reason,
        }
        if self.completed:
            result["_completed"] = True
        if self.notification_only:
            result["_notification_only"] = True
        if self.details:
            result["details"] = [detail.to_legacy() for detail in self.details]
        return result
