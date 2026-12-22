"""angel_heart 回复判断服务类型存根。

协作方需要在自己的仓库中提供同名服务：

    @service_contract("reply-judge")
    class ReplyJudgeService(Protocol):
        async def judge_reply(
            self, *, group_id: str, user_id: str, message: str, is_group: bool
        ) -> dict[str, object]: ...

返回值必须是 JSON 兼容数据。
"""

from typing import Any, Protocol

class ReplyVerdict(Protocol):
    should_reply: bool
    reply_target: str
    reply_strategy: str
    reason: str
    confidence: float

class ReplyJudgeService(Protocol):
    async def judge_reply(
        self, *, group_id: str, user_id: str, message: str, is_group: bool
    ) -> dict[str, Any]: ...
