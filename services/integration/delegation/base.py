"""协作方服务句柄获取与带超时调用。

获取顺序：

1. 已 attach 的组件句柄（长生命周期绑定）。协作方插件重载后，
   宿主会自动重建句柄，组件随之拿到新句柄。
2. ctx.service.require(plugin_id, service_id, timeout=0)
   按需获取。先用 probe() 做一次零等待探测，避免在主链路里空等。

方法调用一律套 asyncio.timeout，超时即视为服务不可用并回退。
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from astrbot.api import logger

try:  # pragma: no cover —— 旧版 AstrBot 没有插件服务
    from astrbot.api.star import ServiceUnavailableError
except Exception:  # noqa: BLE001

    class ServiceUnavailableError(RuntimeError):  # type: ignore[no-redef]
        """旧版宿主没有该异常类型时的占位。"""


__all__ = [
    "ServiceClient",
    "ServiceUnavailableError",
    "DEFAULT_FALLBACK_TIMEOUT",
    "FAILURE_THRESHOLD",
    "COOLDOWN_SECONDS",
    "normalize_plugin_id",
]

DEFAULT_FALLBACK_TIMEOUT = 3.0
"""协作方服务调用超时默认值（秒）。"""

FAILURE_THRESHOLD = 3
"""连续失败多少次后进入冷却，避免服务挂掉时每条消息都打一次远程调用。"""

COOLDOWN_SECONDS = 30.0
"""冷却时长（秒）；冷却期内直接回退本地，不再尝试调用协作方。"""


def normalize_plugin_id(plugin_id: str) -> str:
    """把用户填写的协作方插件 ID 归一化成宿主认可的写法。

    宿主的插件 ID 来自插件 ``metadata.yaml`` 的 author/name，并统一转成小写
    （AstrBot 的 ``StarMetadata.plugin_id``）；``requires_services`` 也要求 ID
    全小写，否则直接抛 ``ValueError: Invalid plugin ID``，连带整个服务绑定中断。

    这里按同一条规则归一化，用户即使填成
    ``KawayiYokami/astrbot_plugin_angel_heart``，也能正确命中宿主里实际注册的
    ``kawayiyokami/astrbot_plugin_angel_heart``。

    Args:
        plugin_id: 用户填写的 ``author/plugin`` 形式 ID。

    Returns:
        归一化后的插件 ID；输入为空时返回空字符串。
    """
    raw = (plugin_id or "").strip()
    if not raw:
        return ""
    author, separator, name = raw.partition("/")
    if not separator:
        return author.lower()
    return f"{author.strip().lower()}/{name.strip().lower().replace('/', '_')}"


class ServiceClient:
    """一个协作方服务的调用客户端。"""

    def __init__(
        self,
        context: Any,
        plugin_id: str,
        service_id: str,
        *,
        timeout: float = DEFAULT_FALLBACK_TIMEOUT,
        label: str = "",
    ) -> None:
        self._context = context
        self._plugin_id = plugin_id
        self._service_id = service_id
        self._timeout = max(0.1, float(timeout))
        self._label = label or f"{plugin_id}:{service_id}"
        self._component: Any = None
        self._field = ""
        self._consecutive_failures = 0
        self._cooldown_until = 0.0
        self._last_error = ""

    def bind_component(self, component: Any, field: str) -> None:
        """绑定已 attach 的组件，调用时优先使用组件句柄。"""
        self._component = component
        self._field = field

    @property
    def plugin_id(self) -> str:
        """协作方插件 ID（author/name）。"""
        return self._plugin_id

    @property
    def service_id(self) -> str:
        """协作方服务 ID。"""
        return self._service_id

    @property
    def label(self) -> str:
        """用于日志的可读标识。"""
        return self._label

    @property
    def timeout(self) -> float:
        """方法调用超时预算（秒）。"""
        return self._timeout

    def _component_handle(self) -> Any | None:
        """从已 attach 的组件上取句柄。"""
        if self._component is None or not self._field:
            return None
        return getattr(self._component, self._field, None)

    async def _acquire_handle(self) -> Any | None:
        """取服务句柄；不可用时返回 None。"""
        handle = self._component_handle()
        if handle is not None:
            return handle

        registry = getattr(self._context, "service", None)
        require = getattr(registry, "require", None)
        if not callable(require):
            return None

        probe = getattr(registry, "probe", None)
        if callable(probe):
            try:
                if not probe(self._plugin_id, self._service_id):
                    return None
            except Exception:  # noqa: BLE001 —— 探测失败按不可用处理
                return None

        try:
            return await require(self._plugin_id, self._service_id, timeout=0)
        except ServiceUnavailableError:
            return None
        except Exception as exc:  # noqa: BLE001 —— 取句柄失败不应打断主流程
            logger.warning(
                f"[服务委托] 获取服务句柄失败：service={self._label} "
                f"error={type(exc).__name__}: {exc}"
            )
            return None

    @property
    def available(self) -> bool:
        """当前是否已绑定到可用句柄（只反映 attach 状态，不触发取数）。"""
        return self._component_handle() is not None

    @property
    def consecutive_failures(self) -> int:
        """连续失败次数。"""
        return self._consecutive_failures

    @property
    def last_error(self) -> str:
        """最近一次失败摘要，供状态面板与排障使用。"""
        return self._last_error

    @property
    def cooling(self) -> bool:
        """是否处于熔断冷却期（冷却期内直接回退本地）。"""
        return self._cooldown_until > time.monotonic()

    def _record_failure(self, reason: str) -> None:
        """记录一次失败；连续失败达到阈值后进入冷却。"""
        self._consecutive_failures += 1
        self._last_error = reason
        if (
            self._consecutive_failures >= FAILURE_THRESHOLD
            and not self.cooling
        ):
            self._cooldown_until = time.monotonic() + COOLDOWN_SECONDS
            logger.warning(
                f"[服务委托] 连续失败 {self._consecutive_failures} 次，进入冷却："
                f"service={self._label} reason={reason} "
                f"cooldown={COOLDOWN_SECONDS}s（冷却期内直接回退本地）"
            )

    def _record_success(self) -> None:
        """调用成功，清空失败计数与冷却。"""
        if self._consecutive_failures:
            logger.info(
                f"[服务委托] 协作方服务已恢复：service={self._label}"
            )
        self._consecutive_failures = 0
        self._cooldown_until = 0.0
        self._last_error = ""

    async def call(self, method_name: str, *args: Any, **kwargs: Any) -> Any | None:
        """调用协作方服务方法。

        任何失败（超时、异常、方法缺失、服务不可用）都返回 None，
        由调用方决定回退策略。日志里带上服务 ID、插件 ID 与异常摘要。
        """
        if self.cooling:
            logger.debug(
                f"[服务委托] 服务处于冷却期，跳过调用并回退本地："
                f"service={self._label} method={method_name}"
            )
            return None

        handle = await self._acquire_handle()
        if handle is None:
            self._record_failure("服务句柄不可用")
            return None

        method = getattr(handle, method_name, None)
        if method is None:
            self._record_failure(f"服务缺少方法 {method_name}")
            logger.warning(
                f"[服务委托] 服务缺少方法：service={self._label} method={method_name}"
            )
            return None

        try:
            async with asyncio.timeout(self._timeout):
                result = await method(*args, **kwargs)
        except TimeoutError:
            self._record_failure(f"调用超时（{self._timeout}s）")
            logger.warning(
                f"[服务委托] 服务调用超时：service={self._label} "
                f"method={method_name} timeout={self._timeout}s"
            )
            return None
        except ServiceUnavailableError as exc:
            self._record_failure(f"服务不可用：{exc}")
            logger.warning(
                f"[服务委托] 服务不可用：service={self._label} "
                f"method={method_name} error={exc}"
            )
            return None
        except Exception as exc:  # noqa: BLE001 —— 协作方异常不得打断主流程
            self._record_failure(f"{type(exc).__name__}: {exc}")
            logger.warning(
                f"[服务委托] 服务调用异常：service={self._label} "
                f"method={method_name} error={type(exc).__name__}: {exc}"
            )
            return None
        self._record_success()
        return result
