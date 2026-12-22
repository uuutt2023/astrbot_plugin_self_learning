"""回复判断委托。

委托启用且协作方服务可用时，「是否回复」改由 angel_heart 判断；
服务不可用或返回空结果时，调用方回退到本插件原有的判断逻辑
（私聊必回 / 群聊需被 @ 或唤醒）。

本插件只读 verdict 的 should_reply 一位，其余字段用于日志与可解释性。
"""

from __future__ import annotations

from typing import Any

from astrbot.api import logger

from ....collab.reply_judge import (
    REPLY_JUDGE_SERVICE_ID,
    ReplyVerdict,
    normalize_verdict,
)
from .base import ServiceClient

__all__ = ["ReplyJudgeDelegate", "resolve_should_reply"]


class ReplyJudgeDelegate:
    """angel_heart 回复判断委托网关。"""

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

    async def judge(
        self,
        *,
        group_id: str,
        user_id: str,
        message: str,
        is_group: bool,
    ) -> ReplyVerdict | None:
        """委托 angel_heart 判断当前消息是否应当回复。

        Args:
            group_id: 会话 / 群组 ID。
            user_id: 发言者 ID。
            message: 消息文本。
            is_group: 是否群聊。

        Returns:
            归一化后的判断结果；未委托、服务不可用或无数据时返回 None。
        """
        if self._client is None:
            return None
        payload = await self._client.call(
            "judge_reply",
            group_id=group_id,
            user_id=user_id,
            message=message,
            is_group=is_group,
        )
        if payload is None:
            return None
        verdict = normalize_verdict(payload)
        if verdict is None:
            logger.warning(
                f"[服务委托] 协作方返回的回复判断数据无法识别："
                f"service={self._client.label}"
            )
        return verdict


async def resolve_should_reply(
    delegate: "ReplyJudgeDelegate | None",
    *,
    group_id: str,
    user_id: str,
    message: str,
    is_group: bool,
) -> tuple[bool | None, ReplyVerdict | None]:
    """委托优先的回复判断。

    Returns:
        (should_reply, verdict)。should_reply 为 None 表示委托没有给出结论
        （未开启委托、服务不可用、返回数据不可识别），调用方应回退到本地判断。
    """
    if delegate is None:
        return None, None
    verdict = await delegate.judge(
        group_id=group_id,
        user_id=user_id,
        message=message,
        is_group=is_group,
    )
    if verdict is None:
        return None, None
    return bool(verdict.get("should_reply")), verdict


def build_reply_client(
    context: Any,
    plugin_id: str,
    *,
    service_id: str = REPLY_JUDGE_SERVICE_ID,
    timeout: float = 4.0,
) -> ServiceClient | None:
    """按配置构造回复判断委托客户端；未开启或未填插件 ID 时返回 None。"""
    if not plugin_id:
        logger.info(
            "[服务委托] 未配置 angel_heart 插件 ID，回复判断委托保持关闭"
        )
        return None
    return ServiceClient(
        context,
        plugin_id,
        service_id,
        timeout=timeout,
        label=f"{plugin_id}:{service_id}",
    )
