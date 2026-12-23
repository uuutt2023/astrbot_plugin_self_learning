"""跨插件服务委托运行时。

本包是 self_learning 作为消费方调用协作方插件服务的全部代码：

- components.py  按配置动态构造 @requires_services 组件并 attach
- base.py        句柄获取与带超时的方法调用
- emotion.py     情绪 / 好感度委托
- reply.py       回复判断委托
- host.py        统一编排与状态上报

设计要点：

1. 默认不委托。只有配置显式开启且协作方服务可用时才走服务路径。
2. 委托失败即回退。服务缺失、未启用、ID 不匹配、超时、抛异常，
   一律回退到本插件原有逻辑，并在日志中给出可读原因。
3. 不复制协作方实现。本包只持有契约与调用代码。
"""

from .base import ServiceClient
from .components import ServiceComponent, build_service_component
from .emotion import EmotionDelegate
from .host import ServiceDelegationHost
from .reader import EmotionStateReader
from .reply import ReplyJudgeDelegate

__all__ = [
    "ServiceClient",
    "ServiceComponent",
    "build_service_component",
    "EmotionDelegate",
    "EmotionStateReader",
    "ReplyJudgeDelegate",
    "ServiceDelegationHost",
]
