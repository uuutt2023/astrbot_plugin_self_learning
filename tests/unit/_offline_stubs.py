"""离线环境下的最小宿主替身。

本仓库的正式测试依赖真实 AstrBot 与 pydantic。本模块只在两者缺失时
提供最小替身，让**跨插件委托**这一层（它本身不依赖宿主内部实现）
可以在没有完整宿主的机器上被验证。

真实宿主存在时（CI、实际部署），本模块不做任何事，直接使用真家伙。
"""

from __future__ import annotations

import enum
import keyword
import re
import sys
import types
from typing import Any

__all__ = ["install"]


def _install_astrbot() -> None:
    """安装最小 astrbot.api 替身。"""
    if "astrbot.api" in sys.modules:
        return
    try:
        import astrbot.api  # noqa: F401

        return
    except Exception:  # noqa: BLE001 —— 宿主未安装
        pass

    class _Logger:
        def __getattr__(self, name: str) -> Any:
            return lambda *args, **kwargs: None

    class ServiceUnavailableError(RuntimeError):
        """服务不可用。"""

    # 宿主的服务 ID 规则：小写 kebab-case。
    _SERVICE_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")

    class ServiceRequirement:
        """服务依赖声明（与 AstrBot 4.30.4+ 语义一致）。

        宿主里它是普通 dataclass，**构造时不做任何校验**；校验发生在
        ``requires_services`` 装饰器里。替身必须保持同样的分工，否则测试
        抓不到「插件 ID 大小写不合法 → 绑定直接中断」这类真实故障。
        """

        def __init__(self, field: str, plugin_id: str, service_id: str) -> None:
            self.field = field
            self.plugin_id = plugin_id
            self.service_id = service_id

    def requires_services(requirements: Any) -> Any:
        """与宿主一致：在装饰时校验 field / plugin_id / service_id。

        宿主的校验规则：插件 ID 必须是 ``作者/插件名``，且两段都全小写
        （含大写字母会被判为 ``Invalid plugin ID``）；服务 ID 必须是小写
        kebab-case。任一不满足都会抛 ``ValueError``。
        """

        def decorate(component: Any) -> Any:
            declared = tuple(requirements)
            if not declared:
                raise ValueError("Declare at least one service requirement")
            for requirement in declared:
                if (
                    not requirement.field.isidentifier()
                    or keyword.iskeyword(requirement.field)
                    or requirement.field.startswith("__")
                ):
                    raise ValueError(f"Invalid service field: {requirement.field!r}")
                author, separator, plugin = requirement.plugin_id.partition("/")
                if not separator or not all(
                    part
                    and part.isprintable()
                    and part == part.strip()
                    and "/" not in part
                    and ":" not in part
                    and part == part.lower()
                    for part in (author, plugin)
                ):
                    raise ValueError(f"Invalid plugin ID: {requirement.plugin_id!r}")
                if not _SERVICE_NAME.fullmatch(requirement.service_id):
                    raise ValueError(f"Invalid service name: {requirement.service_id!r}")
            setattr(
                component,
                "__astrbot_service_requirements__",
                declared,
            )
            return component

        return decorate

    class _EventMessageType(enum.IntFlag):
        GROUP_MESSAGE = 1
        PRIVATE_MESSAGE = 2
        OTHER = 4
        ALL = 7

    class _Filter:
        EventMessageType = _EventMessageType

        @staticmethod
        def event_message_type(*args: Any, **kwargs: Any) -> Any:
            def deco(fn: Any) -> Any:
                return fn

            return deco

        @staticmethod
        def on_llm_request(*args: Any, **kwargs: Any) -> Any:
            def deco(fn: Any) -> Any:
                return fn

            return deco

        @staticmethod
        def after_message_sent(*args: Any, **kwargs: Any) -> Any:
            def deco(fn: Any) -> Any:
                return fn

            return deco

        @staticmethod
        def command(*args: Any, **kwargs: Any) -> Any:
            def deco(fn: Any) -> Any:
                return fn

            return deco

        @staticmethod
        def llm_tool(*args: Any, **kwargs: Any) -> Any:
            def deco(fn: Any) -> Any:
                return fn

            return deco

    class MessageType(enum.IntEnum):
        GROUP_MESSAGE = 0
        PRIVATE_MESSAGE = 1

    class AstrMessageEvent:
        def __init__(self) -> None:
            self._extras: dict[str, Any] = {}

        def set_extra(self, key: str, value: Any) -> None:
            self._extras[key] = value

        def get_extra(self, key: str, default: Any = None) -> Any:
            return self._extras.get(key, default)

    class MessageEventResult:
        def __init__(self, chain: Any = None) -> None:
            self.chain = chain or []

    class ProviderRequest:
        def __init__(self, system_prompt: str = "") -> None:
            self.system_prompt = system_prompt
            self.prompt = ""
            self.contexts: list[dict] = []

    class LLMResponse:
        def __init__(self, completion_text: str = "") -> None:
            self.completion_text = completion_text

    class Provider:
        """模型提供商替身。"""

        def __init__(self, provider_id: str = "stub", provider_name: str = "stub") -> None:
            self.id = provider_id
            self.provider_name = provider_name

    class ProviderType(enum.Enum):
        """Provider 类型（与宿主 astrbot.api.provider.ProviderType 一致）。"""

        CHAT_COMPLETION = "chat_completion"
        SPEECH_TO_TEXT = "speech_to_text"
        TEXT_TO_SPEECH = "text_to_speech"
        EMBEDDING = "embedding"
        RERANK = "rerank"
        DECISION = "decision"

    class DecisionError(RuntimeError):
        """判断提供商不可用或返回非法结果（与宿主语义一致）。"""

    class DecisionBooleanQuestion:
        """布尔判断问题（与宿主 astrbot.api.provider.DecisionBooleanQuestion 一致）。"""

        def __init__(self, instructions: str, criteria: Any = None) -> None:
            self.instructions = instructions
            self.criteria = criteria

    class DecisionChoiceQuestion:
        """选项判断问题。"""

        def __init__(self, instructions: str, criteria: Any) -> None:
            self.instructions = instructions
            self.criteria = criteria

    class DecisionScoreQuestion:
        """评分判断问题。"""

        def __init__(self, instructions: str, criteria: Any) -> None:
            self.instructions = instructions
            self.criteria = criteria

    class DecisionBooleanAnswer:
        """布尔判断答案。"""

        def __init__(self, probability: float) -> None:
            self.probability = probability

    class DecisionChoiceAnswer:
        """选项判断答案。"""

        def __init__(
            self,
            choice: str,
            probability: float = 0.0,
            probabilities: Any = None,
            confidence: float = 0.0,
        ) -> None:
            self.choice = choice
            self.probability = probability
            self.probabilities = probabilities or {}
            self.confidence = confidence

    class DecisionScoreAnswer:
        """评分判断答案。"""

        def __init__(
            self,
            score: float,
            legend: Any = None,
            probabilities: Any = None,
            confidence: float = 0.0,
        ) -> None:
            self.score = score
            self.legend = legend or {}
            self.probabilities = probabilities or {}
            self.confidence = confidence

    class Context:
        pass

    class Star:
        def __init__(self, context: Any = None, config: Any = None) -> None:
            self.context = context
            self.config = config
            self.logger = _Logger()

    class StarTools:
        @classmethod
        def get_data_dir(cls, plugin_name: str | None = None) -> Any:
            import tempfile
            from pathlib import Path

            path = Path(tempfile.gettempdir()) / "astrbot_plugin_data" / (plugin_name or "x")
            path.mkdir(parents=True, exist_ok=True)
            return path

    def register(name: str, author: str, desc: str, version: str, repo: str) -> Any:
        def deco(cls: Any) -> Any:
            return cls

        return deco

    astrbot = types.ModuleType("astrbot")
    api = types.ModuleType("astrbot.api")
    event_mod = types.ModuleType("astrbot.api.event")
    platform_mod = types.ModuleType("astrbot.api.platform")
    provider_mod = types.ModuleType("astrbot.api.provider")
    star_mod = types.ModuleType("astrbot.api.star")

    api.logger = _Logger()
    event_mod.AstrMessageEvent = AstrMessageEvent
    event_mod.MessageEventResult = MessageEventResult
    event_mod.filter = _Filter()
    platform_mod.MessageType = MessageType
    provider_mod.ProviderRequest = ProviderRequest
    provider_mod.LLMResponse = LLMResponse
    provider_mod.Provider = Provider
    provider_mod.ProviderType = ProviderType
    provider_mod.DecisionError = DecisionError
    provider_mod.DecisionBooleanQuestion = DecisionBooleanQuestion
    provider_mod.DecisionChoiceQuestion = DecisionChoiceQuestion
    provider_mod.DecisionScoreQuestion = DecisionScoreQuestion
    provider_mod.DecisionBooleanAnswer = DecisionBooleanAnswer
    provider_mod.DecisionChoiceAnswer = DecisionChoiceAnswer
    provider_mod.DecisionScoreAnswer = DecisionScoreAnswer
    star_mod.Context = Context
    star_mod.Star = Star
    star_mod.StarTools = StarTools
    star_mod.register = register
    star_mod.ServiceRequirement = ServiceRequirement
    star_mod.requires_services = requires_services
    star_mod.ServiceUnavailableError = ServiceUnavailableError

    astrbot.api = api
    api.event = event_mod
    api.platform = platform_mod
    api.provider = provider_mod
    api.star = star_mod

    sys.modules["astrbot"] = astrbot
    sys.modules["astrbot.api"] = api
    sys.modules["astrbot.api.event"] = event_mod
    sys.modules["astrbot.api.platform"] = platform_mod
    sys.modules["astrbot.api.provider"] = provider_mod
    sys.modules["astrbot.api.star"] = star_mod


def _install_pydantic() -> None:
    """安装最小 pydantic 替身。"""
    if "pydantic" in sys.modules:
        return
    try:
        import pydantic  # noqa: F401

        return
    except Exception:  # noqa: BLE001
        pass

    class ValidationError(ValueError):
        """字段校验失败。"""

    class _FieldInfo:
        def __init__(self, default: Any = None, default_factory: Any = None) -> None:
            self.default = default
            self.default_factory = default_factory

    def Field(default: Any = None, *, default_factory: Any = None, **kwargs: Any) -> Any:
        return _FieldInfo(default, default_factory)

    def ConfigDict(**kwargs: Any) -> dict:
        return dict(kwargs)

    def field_validator(*fields: str, mode: str = "after") -> Any:
        def deco(fn: Any) -> Any:
            fn.__validator_fields__ = fields
            return fn

        return deco

    class BaseModel:
        def __init__(self, **data: Any) -> None:
            annotations: dict[str, Any] = {}
            for klass in reversed(type(self).__mro__):
                annotations.update(getattr(klass, "__annotations__", {}) or {})
            for name in annotations:
                if name in data:
                    value = data[name]
                else:
                    default = getattr(type(self), name, None)
                    if isinstance(default, _FieldInfo):
                        value = (
                            default.default_factory()
                            if default.default_factory is not None
                            else default.default
                        )
                    else:
                        value = default
                value = self._run_validator(name, value)
                setattr(self, name, value)

        @classmethod
        def _run_validator(cls, name: str, value: Any) -> Any:
            fn = getattr(cls, name, None)
            if fn is not None and hasattr(fn, "__validator_fields__"):
                return fn(value)
            return value

        def model_dump(self) -> dict:
            return dict(self.__dict__)

    pydantic = types.ModuleType("pydantic")
    pydantic.BaseModel = BaseModel
    pydantic.Field = Field
    pydantic.ConfigDict = ConfigDict
    pydantic.ValidationError = ValidationError
    pydantic.field_validator = field_validator
    sys.modules["pydantic"] = pydantic


def install() -> None:
    """安装所有缺失的替身。"""
    _install_astrbot()
    _install_pydantic()
