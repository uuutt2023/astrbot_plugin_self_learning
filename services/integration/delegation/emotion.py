"""情绪 / 好感度委托。

委托启用且协作方服务可用时，好感度与 Bot 情绪改从 emotionai_pro 读取；
服务不可用或返回空数据时，调用方回退到本插件原有的本地数据源。

本模块只做「取数 + 归一化」，不做任何情绪计算 —— 情绪的语义解释
仍然由协作方负责，本插件只消费其快照。
"""

from __future__ import annotations

from typing import Any

from astrbot.api import logger

from ....collab.emotion_state import (
    EMOTION_STATE_SERVICE_ID,
    AffectionSnapshot,
    MoodSnapshot,
    normalize_affection,
    normalize_mood,
)
from .base import ServiceClient

__all__ = ["EmotionDelegate"]


class EmotionDelegate:
    """emotionai_pro 情绪 / 好感度委托网关。"""

    def __init__(self, client: ServiceClient | None = None) -> None:
        self._client = client

    @property
    def enabled(self) -> bool:
        """是否已配置委托（不代表服务一定可用）。"""
        return self._client is not None

    @property
    def client(self) -> ServiceClient | None:
        """底层服务客户端。"""
        return self._client

    def bind_component(self, component: Any, field: str) -> None:
        """绑定宿主注入句柄的组件。"""
        if self._client is not None:
            self._client.bind_component(component, field)

    async def fetch_affection(
        self, group_id: str, user_id: str
    ) -> AffectionSnapshot | None:
        """读取该用户的好感度快照。

        Args:
            group_id: 会话 / 群组 ID。
            user_id: 用户 ID。

        Returns:
            归一化后的快照；未委托、服务不可用或无数据时返回 None。
        """
        if self._client is None:
            return None
        payload = await self._client.call(
            "get_affection", user_id, group_id=group_id
        )
        if payload is None:
            return None
        snapshot = normalize_affection(payload)
        if snapshot is None:
            logger.warning(
                f"[服务委托] 协作方返回的好感度数据无法识别："
                f"service={self._client.label}"
            )
        return snapshot

    async def fetch_mood(self, group_id: str) -> MoodSnapshot | None:
        """读取 Bot 当前情绪快照。

        Args:
            group_id: 会话 / 群组 ID。

        Returns:
            归一化后的快照；未委托、服务不可用或无数据时返回 None。
        """
        if self._client is None:
            return None
        payload = await self._client.call("get_mood", group_id=group_id)
        if payload is None:
            return None
        snapshot = normalize_mood(payload)
        if snapshot is None:
            logger.warning(
                f"[服务委托] 协作方返回的情绪数据无法识别："
                f"service={self._client.label}"
            )
        return snapshot


def build_emotion_client(
    context: Any,
    plugin_id: str,
    *,
    service_id: str = EMOTION_STATE_SERVICE_ID,
    timeout: float = 4.0,
) -> ServiceClient | None:
    """按配置构造情绪委托客户端；未开启或未填插件 ID 时返回 None。"""
    if not plugin_id:
        logger.info(
            "[服务委托] 未配置 emotionai_pro 插件 ID，情绪/好感度委托保持关闭"
        )
        return None
    return ServiceClient(
        context,
        plugin_id,
        service_id,
        timeout=timeout,
        label=f"{plugin_id}:{service_id}",
    )
