"""按配置动态构造 @requires_services 组件。

AstrBot 的 requires_services 是类装饰器，但协作方插件 ID 来自用户配置，
无法在模块导入期写死。因此这里在运行时按当前配置动态声明依赖，
再由 Star.initialize() 里的 ctx.service.attach() 完成绑定。

之所以能这样做：requires_services 只是把声明写进类属性，
ServiceRequirement 是普通 dataclass，可以在运行时构造。

宿主语义（AstrBot 4.30.4+）：

- 一个组件的全部依赖都可用时，宿主才把句柄注入组件字段。
- 某个协作方没装 / 没启用 / 服务 ID 不匹配时，该组件拿不到句柄，
  组件上的字段保持不存在，调用方据此回退到本地逻辑。
- 协作方热重载后宿主会自动重建句柄并重新注入。
"""

from __future__ import annotations

from typing import Any

from astrbot.api import logger

from .base import normalize_plugin_id

__all__ = ["ServiceComponent", "build_service_component", "service_api_available"]


def service_api_available() -> bool:
    """当前 AstrBot 是否提供插件间服务所需的装饰器。"""
    try:
        from astrbot.api.star import ServiceRequirement, requires_services  # noqa: F401
    except Exception:  # noqa: BLE001 —— 旧版宿主没有这两个符号
        return False
    return True


class ServiceComponent:
    """承载一个协作方服务句柄的组件基类。

    句柄由宿主注入到 field 属性上；宿主只在全部依赖可用时才注入。
    """

    def __init__(self, plugin_id: str, service_id: str, field: str) -> None:
        self.plugin_id = plugin_id
        self.service_id = service_id
        self.field = field
        self.ready = False

    def has_handle(self) -> bool:
        """是否已拿到服务句柄。"""
        return getattr(self, self.field, None) is not None

    async def on_services_ready(self) -> None:
        """宿主注入句柄后调用。"""
        self.ready = True
        logger.info(
            f"[服务委托] 已连接协作方服务：{self.plugin_id}:{self.service_id}"
        )

    async def on_services_lost(self) -> None:
        """协作方卸载或重载导致句柄失效时调用。"""
        self.ready = False
        logger.warning(
            f"[服务委托] 协作方服务已断开：{self.plugin_id}:{self.service_id}，"
            "相关读取将回退到本地逻辑"
        )


def build_service_component(
    plugin_id: str,
    service_id: str,
    field: str,
) -> Any | None:
    """构造一个声明了单个服务依赖的组件。

    Args:
        plugin_id: 协作方插件 ID，格式 author/name。大小写会被归一化成小写，
            因为宿主的插件 ID 一律小写，且 ``requires_services`` 会拒绝
            含大写字母的 ID。
        service_id: 协作方服务 ID，小写 kebab-case。
        field: 宿主注入句柄时使用的属性名。

    Returns:
        组件实例；当前宿主不支持插件服务或声明非法时返回 None。
    """
    normalized_plugin_id = normalize_plugin_id(plugin_id)
    normalized_service_id = (service_id or "").strip().lower()
    if not normalized_plugin_id or not normalized_service_id:
        return None
    try:
        from astrbot.api.star import ServiceRequirement, requires_services
    except Exception:  # noqa: BLE001 —— 旧版宿主没有插件服务
        logger.info(
            "[服务委托] 当前 AstrBot 不支持插件间服务（需要 4.30.4+），"
            "委托功能保持关闭并回退到本地逻辑"
        )
        return None

    try:
        requirement = ServiceRequirement(
            field=field,
            plugin_id=normalized_plugin_id,
            service_id=normalized_service_id,
        )

        # 装饰器会校验 plugin_id / service_id 是否合法，非法时抛 ValueError。
        # 必须在 try 内，否则一次配置笔误会连带中断整个 attach()。
        @requires_services([requirement])
        class _RuntimeServiceComponent(ServiceComponent):
            """按配置动态声明依赖的组件。"""
    except Exception as exc:  # noqa: BLE001 —— 非法 ID 属于配置错误
        logger.warning(
            f"[服务委托] 服务声明无效：plugin={normalized_plugin_id} "
            f"service={normalized_service_id} "
            f"error={type(exc).__name__}: {exc}"
        )
        return None

    return _RuntimeServiceComponent(normalized_plugin_id, normalized_service_id, field)
