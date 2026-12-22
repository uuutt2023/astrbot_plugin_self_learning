"""跨插件协作契约。

本包只放**与其它插件之间的接口约定**，不放任何协作方的实现代码，
也不 import 协作方模块。这样本插件可以在协作方尚未提供服务契约时
先把消费侧写好，等协作方按约定实现即可联通。

目录约定：

- contracts/<service-id>/__init__.pyi  —— 类型存根（与协作方约定的形状）
- emotion_state.py / reply_judge.py    —— 运行时 Protocol 与归一化函数

服务 ID 遵循 AstrBot 规范：小写字母开头，只含小写字母、数字和单个连字符。
"""

__all__ = ["emotion_state", "reply_judge"]
