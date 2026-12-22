"""emotionai_pro 情绪 / 好感度服务类型存根。

协作方需要在自己的仓库中提供同名服务：

    @service_contract("emotion-state")
    class EmotionStateService(Protocol):
        async def get_affection(
            self, user_id: str, *, group_id: str = ""
        ) -> dict[str, object]: ...
        async def get_mood(self, *, group_id: str = "") -> dict[str, object]: ...

返回值必须是 JSON 兼容数据。
"""

from typing import Any, Protocol

class AffectionSnapshot(Protocol):
    affection_level: int
    max_affection: int
    rank: str
    intimacy: int
    stage: str

class MoodSnapshot(Protocol):
    type: str
    intensity: float
    description: str

class EmotionStateService(Protocol):
    async def get_affection(
        self, user_id: str, *, group_id: str = ""
    ) -> dict[str, Any]: ...
    async def get_mood(self, *, group_id: str = "") -> dict[str, Any]: ...
