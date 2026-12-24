"""angel_heart 回复判断服务的消费端契约。

协作方已在 uuutt2023/astrbot_plugin_angel_heart 的 master 分支实现并注册了
reply-judge 服务（见该仓库的 service_protocol.py 与
contract/reply-judge/__init__.pyi）。本模块按消费端约定固化接口形状，
只描述形状，不含协作方实现。

协作方实现的契约（见 docs/integrations.md）::

    服务 ID: reply-judge
    提供方: kawayiyokami/astrbot_plugin_angel_heart（宿主插件 ID 全小写）

    async def judge_reply(
        self, *, group_id: str, user_id: str, message: str, is_group: bool
    ) -> dict:
        '判断当前消息是否应当回复。

        返回键：
            should_reply:  bool   是否回复
            reply_target:  str    回复目标（昵称或 ID，可选）
            reply_strategy: str    策略概述（可选）
            reason:        str    判断理由（可选）
            confidence:    float  置信度 0..1（可选）
        '

返回值必须是 JSON 兼容数据。

本插件只读取 should_reply 这一位来决定是否接话，
其余字段用于日志与可解释性，不会影响本插件的其它行为。
"""

from __future__ import annotations

from typing import Any, Protocol, TypedDict, runtime_checkable

__all__ = [
    "REPLY_JUDGE_SERVICE_ID",
    "ReplyVerdict",
    "ReplyJudgeService",
    "normalize_verdict",
]

REPLY_JUDGE_SERVICE_ID = "reply-judge"
"""协作方服务 ID。AstrBot 要求小写 kebab-case。"""


class ReplyVerdict(TypedDict, total=False):
    """归一化后的回复判断结果。"""

    should_reply: bool
    """是否回复。"""

    reply_target: str
    """回复目标。"""

    reply_strategy: str
    """策略概述。"""

    reason: str
    """判断理由。"""

    confidence: float
    """置信度 0..1。"""

    source: str
    """数据来源标识。"""


@runtime_checkable
class ReplyJudgeService(Protocol):
    """angel_heart 应当提供的回复判断只读服务。"""

    async def judge_reply(
        self, *, group_id: str, user_id: str, message: str, is_group: bool
    ) -> dict[str, Any]:
        """判断当前消息是否应当回复。"""
        ...


_SHOULD_REPLY_KEYS = ("should_reply", "reply", "reply_needed", "need_reply")
_TARGET_KEYS = ("reply_target", "target", "target_user")
_STRATEGY_KEYS = ("reply_strategy", "strategy")
_REASON_KEYS = ("reason", "why", "explanation")
_CONFIDENCE_KEYS = ("confidence", "score", "probability")


def _first_bool(payload: dict[str, Any], keys: tuple[str, ...]) -> bool | None:
    """按候选键顺序取第一个可转成布尔的值。"""
    for key in keys:
        if key not in payload:
            continue
        value = payload.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("true", "yes", "1"):
                return True
            if lowered in ("false", "no", "0"):
                return False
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


def normalize_verdict(payload: Any) -> ReplyVerdict | None:
    """把协作方返回的原始负载归一化成 ReplyVerdict。

    返回 None 表示负载里没有可用的判断结果（调用方据此回退到本地判断）。
    """
    if not isinstance(payload, dict):
        return None
    should_reply = _first_bool(payload, _SHOULD_REPLY_KEYS)
    if should_reply is None:
        return None
    verdict: ReplyVerdict = {"should_reply": should_reply, "source": "angel_heart"}
    target = _first_text(payload, _TARGET_KEYS)
    if target:
        verdict["reply_target"] = target
    strategy = _first_text(payload, _STRATEGY_KEYS)
    if strategy:
        verdict["reply_strategy"] = strategy
    reason = _first_text(payload, _REASON_KEYS)
    if reason:
        verdict["reason"] = reason
    confidence = _first_number(payload, _CONFIDENCE_KEYS)
    if confidence is not None:
        verdict["confidence"] = max(0.0, min(1.0, confidence))
    return verdict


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
