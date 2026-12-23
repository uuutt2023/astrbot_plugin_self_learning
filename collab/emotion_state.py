"""emotionai_pro 情绪 / 好感度服务的消费端契约。

协作方已在 uuutt2023/astrbot_plugin_emotionai_pro 的 feat/collab-phase1-analysis
分支实现并注册了 emotion-state 服务（见该仓库的 service_protocol.py 与
contract/emotion-state/__init__.pyi）。本模块按消费端约定固化接口形状，
只描述形状，不含协作方实现。

协作方实现的契约（见 docs/integrations.md）::

    服务 ID: emotion-state
    提供方: foorgange/astrbot_plugin_emotionai_pro

    async def get_affection(
        self, user_id: str, *, group_id: str = ""
    ) -> dict:
        '返回该用户的好感度快照。

        返回键（至少提供 affection_level 与 max_affection）：
            affection_level: int   好感度分值
            max_affection:   int   分值上限
            rank:            str   排名描述（可选）
            intimacy:        int   亲密度（可选）
            stage:           str   关系阶段（可选）
        '

    async def get_mood(self, *, group_id: str = "") -> dict:
        '返回 Bot 当前情绪快照。

        返回键：
            type:        str   情绪类别
            intensity:   float 强度 0..1（可选）
            description: str   描述（可选）
        '

所有返回值必须是 JSON 兼容数据（字符串、数字、布尔、None、列表、字符串键的字典）。

本插件在消费侧对返回键名做容错归一化（见 normalize_affection / normalize_mood），
所以协作方使用 favor / value / score 等同义键也能被正确读取。
"""

from __future__ import annotations

from typing import Any, Protocol, TypedDict, runtime_checkable

__all__ = [
    "EMOTION_STATE_SERVICE_ID",
    "AffectionSnapshot",
    "MoodSnapshot",
    "EmotionStateService",
    "normalize_affection",
    "normalize_mood",
]

EMOTION_STATE_SERVICE_ID = "emotion-state"
"""协作方服务 ID。AstrBot 要求小写 kebab-case。"""


class AffectionSnapshot(TypedDict, total=False):
    """归一化后的好感度快照，字段与本插件本地读取结构一致。"""

    affection_level: int
    """好感度分值。"""

    max_affection: int
    """分值上限。"""

    rank: str
    """排名描述。"""

    intimacy: int
    """亲密度。"""

    stage: str
    """关系阶段。"""

    source: str
    """数据来源标识，便于审计与排障。"""


class MoodSnapshot(TypedDict, total=False):
    """归一化后的 Bot 情绪快照。"""

    type: str
    """情绪类别。"""

    intensity: float
    """情绪强度 0..1。"""

    description: str
    """情绪描述。"""

    source: str
    """数据来源标识。"""


@runtime_checkable
class EmotionStateService(Protocol):
    """emotionai_pro 应当提供的情绪 / 好感度只读服务。"""

    async def get_affection(
        self, user_id: str, *, group_id: str = ""
    ) -> dict[str, Any]:
        """返回该用户的好感度快照。"""
        ...

    async def get_mood(self, *, group_id: str = "") -> dict[str, Any]:
        """返回 Bot 当前情绪快照。"""
        ...


_AFFECTION_LEVEL_KEYS = ("affection_level", "affection", "favor", "value", "score", "level")
_MAX_AFFECTION_KEYS = ("max_affection", "max", "max_value", "max_score", "maximum")
_RANK_KEYS = ("rank", "ranking", "rank_text", "rank_desc")
_INTIMACY_KEYS = ("intimacy", "intimacy_level", "closeness")
_STAGE_KEYS = ("stage", "relationship_stage", "relation_stage", "band")
_MOOD_TYPE_KEYS = ("type", "mood_type", "name", "current_mood", "dominant_emotion", "label")
_MOOD_INTENSITY_KEYS = ("intensity", "strength", "score", "value")
_MOOD_DESC_KEYS = ("description", "desc", "detail", "reason")


def _first_number(payload: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    """按候选键顺序取第一个可转成数字的值。"""
    for key in keys:
        if key not in payload:
            continue
        value = payload.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                continue
    return None


def _first_text(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    """按候选键顺序取第一个非空字符串。"""
    for key in keys:
        value = payload.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def normalize_affection(payload: Any) -> AffectionSnapshot | None:
    """把协作方返回的原始负载归一化成 AffectionSnapshot。

    返回 None 表示负载里没有可用的好感度信息（调用方据此回退到本地数据）。
    """
    if not isinstance(payload, dict):
        return None
    level = _first_number(payload, _AFFECTION_LEVEL_KEYS)
    if level is None:
        return None
    maximum = _first_number(payload, _MAX_AFFECTION_KEYS)
    snapshot: AffectionSnapshot = {
        "affection_level": int(round(level)),
        "max_affection": int(round(maximum)) if maximum is not None else 100,
    }
    rank = _first_text(payload, _RANK_KEYS)
    if rank:
        snapshot["rank"] = rank
    intimacy = _first_number(payload, _INTIMACY_KEYS)
    if intimacy is not None:
        snapshot["intimacy"] = int(round(intimacy))
    stage = _first_text(payload, _STAGE_KEYS)
    if stage:
        snapshot["stage"] = stage
    snapshot["source"] = "emotionai_pro"
    return snapshot


def normalize_mood(payload: Any) -> MoodSnapshot | None:
    """把协作方返回的原始负载归一化成 MoodSnapshot。"""
    if not isinstance(payload, dict):
        return None
    mood_type = _first_text(payload, _MOOD_TYPE_KEYS)
    intensity = _first_number(payload, _MOOD_INTENSITY_KEYS)
    description = _first_text(payload, _MOOD_DESC_KEYS)
    if not mood_type and not description:
        return None
    snapshot: MoodSnapshot = {"source": "emotionai_pro"}
    if mood_type:
        snapshot["type"] = mood_type
    if intensity is not None:
        snapshot["intensity"] = max(0.0, min(1.0, intensity))
    if description:
        snapshot["description"] = description
    return snapshot
