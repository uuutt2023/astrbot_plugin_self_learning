"""情绪 / 好感度的统一读取器：委托优先，本地兜底。

所有读取点（提示词注入、/好感度 命令、好感度只读查询、情绪面板）都通过本
读取器取数，避免每个调用点各写一遍「先委托、后本地」的分支，也避免某个调用点
忘记做降级处理。

规则：

1. 委托未开启 -> 直接走本地数据源，行为与未引入协作时完全一致。
2. 委托已开启但服务不可用 / 超时 / 抛异常 / 返回不可识别 -> 回退本地数据源。
3. 读取器本身不抛异常，调用方拿到的永远是「有值或 None」。
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Optional

from astrbot.api import logger

__all__ = ["EmotionStateReader"]

AffectionFetcher = Callable[[str, str], Awaitable[Any]]
MoodFetcher = Callable[[str], Awaitable[Any]]


class EmotionStateReader:
    """委托优先、本地兜底的情绪/好感度读取器。"""

    def __init__(
        self,
        delegate: Any = None,
        *,
        local_affection: Optional[AffectionFetcher] = None,
        local_mood: Optional[MoodFetcher] = None,
    ) -> None:
        self._delegate = delegate
        self._local_affection = local_affection
        self._local_mood = local_mood

    # -- 装配 -------------------------------------------------------

    @property
    def delegate(self) -> Any:
        """当前使用的委托网关（未开启时为 None）。"""
        return self._delegate

    @property
    def delegated(self) -> bool:
        """是否已配置委托（不代表服务一定可用）。"""
        delegate = self._delegate
        return delegate is not None and bool(getattr(delegate, "enabled", False))

    def bind_local(
        self,
        *,
        affection: Optional[AffectionFetcher] = None,
        mood: Optional[MoodFetcher] = None,
    ) -> None:
        """绑定本地数据源兜底。"""
        if affection is not None:
            self._local_affection = affection
        if mood is not None:
            self._local_mood = mood

    # -- 读取 -------------------------------------------------------

    async def get_affection(self, group_id: str, user_id: str) -> Optional[dict]:
        """读取用户好感度快照。

        Returns:
            归一化后的好感度字典；没有任何可用数据时返回 None。
        """
        if self.delegated:
            try:
                snapshot = await self._delegate.fetch_affection(group_id, user_id)
            except Exception as exc:  # noqa: BLE001 —— 读取器不打断调用方
                logger.warning(
                    f"[服务委托] 读取好感度失败，回退本地："
                    f"{type(exc).__name__}: {exc}"
                )
                snapshot = None
            if snapshot:
                return dict(snapshot)
            logger.debug(
                "[服务委托] 协作方未返回好感度数据，回退本地数据源"
                f"（群组: {group_id}）"
            )
        if callable(self._local_affection):
            return await self._local_affection(group_id, user_id)
        return None

    async def get_mood(self, group_id: str) -> Optional[Any]:
        """读取 Bot 当前情绪。

        Returns:
            归一化后的情绪字典（或本地情绪对象）；没有数据时返回 None。
        """
        if self.delegated:
            try:
                snapshot = await self._delegate.fetch_mood(group_id)
            except Exception as exc:  # noqa: BLE001 —— 读取器不打断调用方
                logger.warning(
                    f"[服务委托] 读取情绪失败，回退本地："
                    f"{type(exc).__name__}: {exc}"
                )
                snapshot = None
            if snapshot:
                return dict(snapshot)
            logger.debug(
                "[服务委托] 协作方未返回情绪数据，回退本地数据源"
                f"（群组: {group_id}）"
            )
        if callable(self._local_mood):
            return await self._local_mood(group_id)
        return None
