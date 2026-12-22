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
from typing import Any

from astrbot.api import logger

try:  # pragma: no cover —— 旧版 AstrBot 没有插件服务
    from astrbot.api.star import ServiceUnavailableError
except Exception:  # noqa: BLE001

    class ServiceUnavailableError(RuntimeError):  # type: ignore[no-redef]
        """旧版宿主没有该异常类型时的占位。"""


__all__ = ["ServiceClient", "ServiceUnavailableError"]


class ServiceClient:
    """一个协作方服务的调用客户端。"""

    def __init__(
        self,
        context: Any,
        plugin_id: str,
        service_id: str,
        *,
        timeout: float = 4.0,
        label: str = "",
    ) -> None:
        self._context = context
        self._plugin_id = plugin_id
        self._service_id = service_id
        self._timeout = max(0.1, float(timeout))
        self._label = label or f"{plugin_id}:{service_id}"
        self._component: Any = None
        self._field = ""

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

    async def call(self, method_name: str, *args: Any, **kwargs: Any) -> Any | None:
        """调用协作方服务方法。

        任何失败（超时、异常、方法缺失、服务不可用）都返回 None，
        由调用方决定回退策略。日志里带上服务 ID、插件 ID 与异常摘要。
        """
        handle = await self._acquire_handle()
        if handle is None:
            return None

        method = getattr(handle, method_name, None)
        if method is None:
            logger.warning(
                f"[服务委托] 服务缺少方法：service={self._label} method={method_name}"
            )
            return None

        try:
            async with asyncio.timeout(self._timeout):
                return await method(*args, **kwargs)
        except TimeoutError:
            logger.warning(
                f"[服务委托] 服务调用超时：service={self._label} "
                f"method={method_name} timeout={self._timeout}s"
            )
            return None
        except ServiceUnavailableError as exc:
            logger.warning(
                f"[服务委托] 服务不可用：service={self._label} "
                f"method={method_name} error={exc}"
            )
            return None
        except Exception as exc:  # noqa: BLE001 —— 协作方异常不得打断主流程
            logger.warning(
                f"[服务委托] 服务调用异常：service={self._label} "
                f"method={method_name} error={type(exc).__name__}: {exc}"
            )
            return None
