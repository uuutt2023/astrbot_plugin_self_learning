"""跨插件服务委托的统一编排。

职责：

1. 读配置，决定两个委托是否开启；
2. 构造 ServiceClient 与 @requires_services 组件；
3. 在 Star.initialize() 阶段 attach 组件，让宿主托管句柄生命周期；
4. 对外暴露 status()，供日志与功能融合页展示。

关闭委托时（默认），emotion / reply 两个委托的 client 都是 None，
所有读取点直接走原有本地逻辑，行为与 main 分支一致。
"""

from __future__ import annotations

from typing import Any

from astrbot.api import logger

from .base import DEFAULT_FALLBACK_TIMEOUT, ServiceClient, normalize_plugin_id
from .components import build_service_component
from .emotion import EmotionDelegate, build_emotion_client
from .reader import EmotionStateReader
from .reply import ReplyJudgeDelegate, build_reply_client

__all__ = ["ServiceDelegationHost", "read_config_value"]


def read_config_value(config_like: Any, key: str, default: Any = None) -> Any:
    """从配置对象或配置字典里取值。

    插件配置既可能是 pydantic 模型，也可能是普通字典，
    这里统一按「先对象属性、再字典键」的方式读取。
    """
    if config_like is None:
        return default
    if isinstance(config_like, dict):
        return config_like.get(key, default)
    value = getattr(config_like, key, None)
    if value is None:
        return default
    return value


class ServiceDelegationHost:
    """跨插件服务委托宿主。"""

    EMOTION_FIELD = "emotion_service"
    """宿主注入情绪服务句柄时使用的属性名。"""

    REPLY_FIELD = "reply_service"
    """宿主注入回复判断服务句柄时使用的属性名。"""

    def __init__(self, context: Any, config: Any) -> None:
        self._context = context
        self._config = config
        self.emotion = EmotionDelegate()
        self.reply = ReplyJudgeDelegate()
        self._components: list[Any] = []
        self._attached = False

    # -- 配置 -------------------------------------------------------

    @property
    def emotion_enabled(self) -> bool:
        """情绪 / 好感度委托开关。"""
        return bool(
            read_config_value(self._config, "enable_emotion_delegation", False)
        )

    @property
    def emotion_provider(self) -> str:
        """emotionai_pro 插件 ID（author/name，已归一化成小写）。

        宿主里的插件 ID 一律小写（metadata.yaml 的 author/name 转小写），
        这里先归一化再使用，用户填成大写也能正确命中。
        """
        return normalize_plugin_id(
            read_config_value(self._config, "emotion_service_provider", "") or ""
        )

    @property
    def emotion_service_id(self) -> str:
        """情绪服务 ID（小写，与宿主注册的服务名一致）。"""
        return str(
            read_config_value(self._config, "emotion_service_id", "emotion-state")
            or "emotion-state"
        ).strip().lower()

    @property
    def reply_enabled(self) -> bool:
        """回复判断委托开关。"""
        return bool(
            read_config_value(self._config, "enable_reply_judge_delegation", False)
        )

    @property
    def reply_provider(self) -> str:
        """angel_heart 插件 ID（author/name，已归一化成小写）。

        宿主里的插件 ID 一律小写（metadata.yaml 的 author/name 转小写），
        这里先归一化再使用，用户填成大写也能正确命中。
        """
        return normalize_plugin_id(
            read_config_value(self._config, "reply_judge_service_provider", "") or ""
        )

    @property
    def reply_service_id(self) -> str:
        """回复判断服务 ID（小写，与宿主注册的服务名一致）。"""
        return str(
            read_config_value(self._config, "reply_judge_service_id", "reply-judge")
            or "reply-judge"
        ).strip().lower()

    @property
    def timeout(self) -> float:
        """协作调用超时预算（秒）。

        优先读新字段 collaboration_fallback_timeout；兼容旧字段
        delegation_service_timeout，再回落到默认值 3 秒。
        """
        raw = read_config_value(self._config, "collaboration_fallback_timeout", None)
        if raw is None:
            raw = read_config_value(self._config, "delegation_service_timeout", None)
        if raw is None:
            raw = DEFAULT_FALLBACK_TIMEOUT
        try:
            return max(0.1, float(raw))
        except (TypeError, ValueError):
            return DEFAULT_FALLBACK_TIMEOUT

    # -- 生命周期 ---------------------------------------------------

    def setup(self) -> None:
        """按配置构造委托客户端（不接触宿主服务注册表）。"""
        if self.emotion_enabled and self.emotion_provider:
            client = build_emotion_client(
                self._context,
                self.emotion_provider,
                service_id=self.emotion_service_id,
                timeout=self.timeout,
            )
            self.emotion = EmotionDelegate(client)
        else:
            self.emotion = EmotionDelegate()

        if self.reply_enabled and self.reply_provider:
            client = build_reply_client(
                self._context,
                self.reply_provider,
                service_id=self.reply_service_id,
                timeout=self.timeout,
            )
            self.reply = ReplyJudgeDelegate(client)
        else:
            self.reply = ReplyJudgeDelegate()

    def attach(self) -> list[Any]:
        """把组件交给宿主托管。

        必须在 Star.initialize() 中调用：宿主只在插件初始化期间接受 attach，
        否则会抛 RuntimeError。
        """
        registry = getattr(self._context, "service", None)
        attach = getattr(registry, "attach", None)
        if not callable(attach):
            logger.info(
                "[服务委托] 当前 AstrBot 不支持插件间服务（需要 4.30.4+），"
                "委托功能保持关闭并回退到本地逻辑"
            )
            return []

        self._components = []
        if self.emotion.enabled:
            try:
                component = build_service_component(
                    self.emotion_provider, self.emotion_service_id, self.EMOTION_FIELD
                )
                if component is not None:
                    self.emotion.bind_component(component, self.EMOTION_FIELD)
                    attach(component)
                    self._components.append(component)
            except Exception as exc:  # noqa: BLE001 —— attach 失败不应阻断加载
                logger.warning(
                    f"[服务委托] 绑定情绪服务组件失败："
                    f"plugin={self.emotion_provider} error={type(exc).__name__}: {exc}"
                )

        if self.reply.enabled:
            try:
                component = build_service_component(
                    self.reply_provider, self.reply_service_id, self.REPLY_FIELD
                )
                if component is not None:
                    self.reply.bind_component(component, self.REPLY_FIELD)
                    attach(component)
                    self._components.append(component)
            except Exception as exc:  # noqa: BLE001 —— attach 失败不应阻断加载
                logger.warning(
                    f"[服务委托] 绑定回复判断服务组件失败："
                    f"plugin={self.reply_provider} error={type(exc).__name__}: {exc}"
                )

        self._attached = True
        self.log_status()
        return list(self._components)

    # -- 状态 -------------------------------------------------------

    @property
    def attached(self) -> bool:
        """是否已向宿主提交过组件。"""
        return self._attached

    @property
    def reader(self) -> EmotionStateReader:
        """情绪/好感度统一读取器（委托优先，本地回退）。

        读取点只需要拿到这个对象，不必各自实现「先委托、后本地」的分支。
        """
        return EmotionStateReader(self.emotion)

    def status(self) -> dict[str, Any]:
        """协作状态快照（供日志、面板与排障使用）。"""
        emotion_client = self.emotion.client
        reply_client = self.reply.client
        return {
            "emotion_enabled": self.emotion_enabled,
            "emotion_provider": self.emotion_provider,
            "emotion_service_id": self.emotion_service_id,
            "emotion_service_bound": emotion_client.available
            if emotion_client
            else False,
            "emotion_degraded": emotion_client.cooling if emotion_client else False,
            "emotion_failures": emotion_client.consecutive_failures
            if emotion_client
            else 0,
            "emotion_last_error": emotion_client.last_error if emotion_client else "",
            "reply_enabled": self.reply_enabled,
            "reply_provider": self.reply_provider,
            "reply_service_id": self.reply_service_id,
            "reply_service_bound": reply_client.available if reply_client else False,
            "reply_degraded": reply_client.cooling if reply_client else False,
            "reply_failures": reply_client.consecutive_failures if reply_client else 0,
            "reply_last_error": reply_client.last_error if reply_client else "",
            "timeout": self.timeout,
            "components": len(self._components),
        }

    def log_status(self) -> None:
        """打印一次委托状态。"""
        status = self.status()
        if status["emotion_enabled"]:
            if status["emotion_degraded"]:
                logger.warning(
                    "[服务委托] 情绪/好感度协作服务连续失败，已进入冷却："
                    f"{status['emotion_provider']}:{status['emotion_service_id']} "
                    f"reason={status['emotion_last_error']}"
                )
            elif status["emotion_service_bound"]:
                logger.info(
                    "[服务委托] 情绪/好感度已委托给 "
                    f"{status['emotion_provider']}:{status['emotion_service_id']}"
                )
            else:
                logger.info(
                    "[服务委托] 已开启情绪/好感度委托，但协作方服务 "
                    f"{status['emotion_provider']}:{status['emotion_service_id']} "
                    "当前不可用，相关读取回退到本地数据"
                )
        else:
            logger.info("[服务委托] 情绪/好感度委托未开启，使用本地数据")

        if status["reply_enabled"]:
            if status["reply_service_bound"]:
                logger.info(
                    "[服务委托] 回复判断已委托给 "
                    f"{status['reply_provider']}:{status['reply_service_id']}"
                )
            else:
                logger.info(
                    "[服务委托] 已开启回复判断委托，但协作方服务 "
                    f"{status['reply_provider']}:{status['reply_service_id']} "
                    "当前不可用，相关判断回退到本地逻辑"
                )
        else:
            logger.info("[服务委托] 回复判断委托未开启，使用本地判断")
