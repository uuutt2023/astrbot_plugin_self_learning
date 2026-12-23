"""协作状态快照：供面板、日志与排障使用。

面板只展示「协作是否开启 / 服务是否绑定 / 协作方当前心情」；
排行榜、分布等聚合数据仍来自本地数据库 —— 协作契约只提供单用户与全局
心情查询，不提供全量聚合，避免与协作方内部结构耦合。
"""

from __future__ import annotations

from typing import Any, Dict

from astrbot.api import logger

__all__ = ["collaboration_snapshot"]


async def collaboration_snapshot(host: Any, *, mood_group_id: str = "") -> Dict[str, Any]:
    """读取协作宿主状态。

    Args:
        host: 协作宿主（ServiceDelegationHost）；为 None 时返回不可用说明。
        mood_group_id: 读取协作方心情时标注的会话 ID。

    Returns:
        可直接 JSON 序列化的状态字典。
    """
    if host is None:
        return {"available": False, "reason": "协作宿主未初始化"}
    try:
        status = host.status()
    except Exception as exc:  # noqa: BLE001 —— 状态读取失败不应影响面板
        logger.debug(f"[协作状态] 读取协作状态失败: {exc}")
        return {"available": False, "reason": "协作状态不可读"}
    payload: Dict[str, Any] = {
        "available": True,
        "emotion": {
            "enabled": status.get("emotion_enabled", False),
            "provider": status.get("emotion_provider", ""),
            "service_id": status.get("emotion_service_id", ""),
            "bound": status.get("emotion_service_bound", False),
            "degraded": status.get("emotion_degraded", False),
            "last_error": status.get("emotion_last_error", ""),
        },
        "reply": {
            "enabled": status.get("reply_enabled", False),
            "provider": status.get("reply_provider", ""),
            "service_id": status.get("reply_service_id", ""),
            "bound": status.get("reply_service_bound", False),
            "degraded": status.get("reply_degraded", False),
            "last_error": status.get("reply_last_error", ""),
        },
        "timeout": status.get("timeout", 3.0),
    }
    delegate = getattr(host, "emotion", None)
    if delegate is not None and getattr(delegate, "enabled", False):
        try:
            snapshot = await delegate.fetch_mood(mood_group_id)
        except Exception as exc:  # noqa: BLE001 —— 协作方异常不得影响面板
            logger.debug(f"[协作状态] 读取协作方情绪失败: {exc}")
            snapshot = None
        payload["mood"] = dict(snapshot) if snapshot else None
    return payload
