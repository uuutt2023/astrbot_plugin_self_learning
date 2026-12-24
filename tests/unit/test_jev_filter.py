"""筛选流程的 Jev（判断提供商）选项单元测试。

覆盖验收要求：

1. Jev 筛选正常返回 —— 判断提供商的类型化答案映射为既有筛选结果；
2. Jev 不可用 / 抛 DecisionError —— 回退聊天模型筛选，无聊天模型则安全降级；
3. 默认关闭 —— 行为与分支原有行为完全一致（完全不触碰判断提供商）。

测试直接驱动真实的 FrameworkLLMAdapter 与 MultidimensionalAnalyzer，
只替换宿主的 Provider / DecisionService 两个边界。
"""

import asyncio
import sys
import types
from pathlib import Path
from types import SimpleNamespace

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))
if str(PACKAGE_ROOT / "tests" / "unit") not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT / "tests" / "unit"))

from _offline_stubs import install as install_offline_stubs

install_offline_stubs()

PKG = "astrbot_plugin_self_learning"


def _ensure_package(name: str, path: Path) -> types.ModuleType:
    """预置包壳，绕开 services/analysis/__init__.py 的重型导入链。"""
    module = sys.modules.get(name)
    if module is None:
        module = types.ModuleType(name)
        module.__path__ = [str(path)]
        sys.modules[name] = module
    return module


_ensure_package(PKG, PACKAGE_ROOT)
_ensure_package(f"{PKG}.services", PACKAGE_ROOT / "services")
_ensure_package(f"{PKG}.services.analysis", PACKAGE_ROOT / "services" / "analysis")

# 沙箱没有 sqlalchemy，用替身绕开 services/database 的真实导入。
_fake_database = types.ModuleType(f"{PKG}.services.database")
_fake_database.DatabaseManager = object
sys.modules[f"{PKG}.services.database"] = _fake_database

from astrbot.api.provider import (  # noqa: E402
    DecisionBooleanAnswer,
    DecisionError,
    ProviderType,
)
from astrbot_plugin_self_learning.config import PluginConfig  # noqa: E402
from astrbot_plugin_self_learning.core import framework_llm_adapter as adapter_module  # noqa: E402
from astrbot_plugin_self_learning.core.framework_llm_adapter import (  # noqa: E402
    FrameworkLLMAdapter,
)
from astrbot_plugin_self_learning.services.analysis import (  # noqa: E402
    multidimensional_analyzer as analyzer_module,
)
from astrbot_plugin_self_learning.services.analysis.multidimensional_analyzer import (  # noqa: E402
    MultidimensionalAnalyzer,
)
from astrbot_plugin_self_learning.statics import prompts as prompts_module  # noqa: E402


class _RecordingLogger:
    """记录日志文本，用于断言日志里带有 provider_id 与异常摘要。"""

    def __init__(self) -> None:
        self.records = []

    def _record(self, level: str, message: str) -> None:
        self.records.append((level, str(message)))

    def debug(self, message, *args, **kwargs):
        self._record("debug", message)

    def info(self, message, *args, **kwargs):
        self._record("info", message)

    def warning(self, message, *args, **kwargs):
        self._record("warning", message)

    def error(self, message, *args, **kwargs):
        self._record("error", message)

    def warning_or_error(self):
        return [text for level, text in self.records if level in {"warning", "error"}]


class _FakeProvider:
    """聊天模型 Provider 替身。"""

    def __init__(self, provider_id: str, completion_text: str = "0.0") -> None:
        self._meta = SimpleNamespace(
            id=provider_id,
            provider_type=ProviderType.CHAT_COMPLETION,
            model="fake-chat-model",
        )
        self.completion_text = completion_text
        self.prompts = []

    def meta(self):
        return self._meta

    async def text_chat(self, prompt, contexts=None, system_prompt=None, **kwargs):
        self.prompts.append(prompt)
        return SimpleNamespace(completion_text=self.completion_text)


class _FakeDecisionProvider:
    """判断提供商替身（只提供 meta，类型必须是 decision）。"""

    def __init__(self, provider_id: str) -> None:
        self._meta = SimpleNamespace(
            id=provider_id,
            provider_type=ProviderType.DECISION,
            model="fake-decision-model",
        )

    def meta(self):
        return self._meta


class _FakeDecisionService:
    """context.decision 替身。"""

    def __init__(self, probability=None, error=None, answer=None) -> None:
        self.probability = probability
        self.error = error
        self.answer = answer
        self.calls = []

    async def ask(self, questions, state=None, provider_id=None):
        self.calls.append(
            {"questions": questions, "state": state, "provider_id": provider_id}
        )
        if self.error is not None:
            raise self.error
        if self.answer is not None:
            return {"answer": self.answer}
        return {"answer": DecisionBooleanAnswer(self.probability)}


class _FakeContext:
    """插件 Context 替身。"""

    def __init__(self, providers=None, decision=None) -> None:
        self._providers = {
            provider.meta().id: provider for provider in (providers or [])
        }
        self.decision = decision

    def get_all_providers(self):
        return list(self._providers.values())

    def get_provider_by_id(self, provider_id):
        return self._providers.get(provider_id)


def _make_config(**overrides):
    base = {
        "filter_provider_id": None,
        "refine_provider_id": None,
        "reinforce_provider_id": None,
        "enable_jev_filter": False,
        "jev_filter_provider_id": None,
        "confidence_threshold": 0.7,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _build(decision=None, chat_provider=None, config=None, decision_provider_id=None):
    """组装适配器 + 分析器。"""
    providers = []
    if chat_provider is not None:
        providers.append(chat_provider)
    if decision_provider_id:
        providers.append(_FakeDecisionProvider(decision_provider_id))

    context = _FakeContext(providers=providers, decision=decision)
    adapter = FrameworkLLMAdapter(context)
    adapter.initialize_providers(config or _make_config())
    analyzer = MultidimensionalAnalyzer(
        config or _make_config(),
        db_manager=None,
        context=context,
        llm_adapter=adapter,
        prompts=prompts_module,
    )
    return adapter, analyzer


# --- 1. Jev 正常返回 -> 映射为既有筛选结果 ---


def test_jev_filter_maps_probability_to_filter_result():
    decision = _FakeDecisionService(probability=0.9)
    adapter, analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True,
            jev_filter_provider_id="jev-main",
            filter_provider_id=None,
        ),
        decision_provider_id="jev-main",
    )

    assert adapter.has_jev_filter_provider() is True

    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    assert passed is True

    # 判断提供商确实被调用，且 state 携带了消息与人格描述
    assert len(decision.calls) == 1
    call = decision.calls[0]
    assert call["provider_id"] == "jev-main"
    assert call["state"]["message_text"] == "今天天气真好"
    assert call["state"]["current_persona_description"] == "活泼的二次元少女"
    # 使用布尔判断问题，指令来自新增的 Jev 指令模板
    question = call["questions"]["answer"]
    assert question.instructions == prompts_module.JEV_FILTER_MESSAGE_INSTRUCTIONS


def test_jev_filter_probability_below_threshold_rejects_message():
    decision = _FakeDecisionService(probability=0.3)
    _adapter, analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True, jev_filter_provider_id="jev-main"
        ),
        decision_provider_id="jev-main",
    )

    passed = asyncio.run(analyzer.filter_message_with_llm("嗯", "活泼的二次元少女"))
    assert passed is False


def test_jev_probability_is_normalized_into_unit_range():
    decision = _FakeDecisionService(probability=1.4)
    adapter, _analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True, jev_filter_provider_id="jev-main"
        ),
        decision_provider_id="jev-main",
    )

    confidence = asyncio.run(
        adapter.jev_filter_decision(instructions="判断这条消息是否值得保留")
    )
    assert confidence == 1.0


# --- 2. DecisionError -> 回退聊天模型 / 安全降级 ---


def test_decision_error_falls_back_to_chat_filter():
    decision = _FakeDecisionService(error=DecisionError("provider unavailable"))
    chat_provider = _FakeProvider("chat-main", completion_text="0.85")
    _adapter, analyzer = _build(
        decision=decision,
        chat_provider=chat_provider,
        config=_make_config(
            enable_jev_filter=True,
            jev_filter_provider_id="jev-main",
            filter_provider_id="chat-main",
        ),
        decision_provider_id="jev-main",
    )

    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    assert passed is True
    # 确实回退到了聊天模型
    assert len(chat_provider.prompts) == 1


def test_decision_error_falls_back_to_chat_filter_below_threshold():
    decision = _FakeDecisionService(error=DecisionError("provider unavailable"))
    chat_provider = _FakeProvider("chat-main", completion_text="0.1")
    _adapter, analyzer = _build(
        decision=decision,
        chat_provider=chat_provider,
        config=_make_config(
            enable_jev_filter=True,
            jev_filter_provider_id="jev-main",
            filter_provider_id="chat-main",
        ),
        decision_provider_id="jev-main",
    )

    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    assert passed is False


def test_decision_error_without_chat_provider_degrades_safely():
    decision = _FakeDecisionService(error=DecisionError("provider unavailable"))
    _adapter, analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True, jev_filter_provider_id="jev-main"
        ),
        decision_provider_id="jev-main",
    )

    # 没有可用的筛选 Provider：沿用原有降级行为（放行），且不抛异常
    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    assert passed is True


def test_decision_error_is_logged_with_provider_id(monkeypatch):
    recorder = _RecordingLogger()
    monkeypatch.setattr(adapter_module, "logger", recorder)

    decision = _FakeDecisionService(error=DecisionError("boom"))
    adapter, _analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True, jev_filter_provider_id="jev-main"
        ),
        decision_provider_id="jev-main",
    )

    confidence = asyncio.run(
        adapter.jev_filter_decision(instructions="判断这条消息是否值得保留")
    )
    assert confidence is None

    warnings = recorder.warning_or_error()
    assert warnings, "DecisionError 必须留下可读日志"
    assert any("jev-main" in text for text in warnings)
    assert any("boom" in text for text in warnings)


def test_invalid_decision_answer_is_treated_as_failure():
    decision = _FakeDecisionService(answer="not-a-boolean-answer")
    adapter, _analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True, jev_filter_provider_id="jev-main"
        ),
        decision_provider_id="jev-main",
    )

    confidence = asyncio.run(
        adapter.jev_filter_decision(instructions="判断这条消息是否值得保留")
    )
    assert confidence is None


def test_missing_decision_service_degrades_without_crash():
    # context 上没有 decision 服务（老宿主或未配置判断提供商）
    decision = None
    _adapter, analyzer = _build(
        decision=decision,
        config=_make_config(
            enable_jev_filter=True, jev_filter_provider_id="jev-main"
        ),
    )

    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    assert passed is True


# --- 3. 默认关闭 -> 行为不变 ---


def test_jev_disabled_keeps_original_chat_filter_behaviour():
    decision = _FakeDecisionService(probability=0.95)
    chat_provider = _FakeProvider("chat-main", completion_text="0.2")
    adapter, analyzer = _build(
        decision=decision,
        chat_provider=chat_provider,
        config=_make_config(
            enable_jev_filter=False,
            jev_filter_provider_id="jev-main",
            filter_provider_id="chat-main",
        ),
        decision_provider_id="jev-main",
    )

    assert adapter.has_jev_filter_provider() is False

    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    # 仍然走聊天模型路径：0.2 < 0.7 -> 不通过
    assert passed is False
    # 判断提供商一次都没被调用
    assert decision.calls == []
    assert len(chat_provider.prompts) == 1


def test_jev_disabled_without_any_provider_keeps_degrade_behaviour():
    decision = _FakeDecisionService(probability=0.95)
    _adapter, analyzer = _build(
        decision=decision,
        config=_make_config(enable_jev_filter=False),
    )

    passed = asyncio.run(
        analyzer.filter_message_with_llm("今天天气真好", "活泼的二次元少女")
    )
    assert passed is True
    assert decision.calls == []


# --- 4. 配置读取：默认关闭 + 分组/平铺两种写法 ---


def test_config_defaults_keep_jev_filter_disabled():
    config = PluginConfig.create_from_config({})

    assert config.enable_jev_filter is False
    assert config.jev_filter_provider_id is None


def test_config_reads_jev_filter_options_from_model_configuration_group():
    config = PluginConfig.create_from_config(
        {
            "Model_Configuration": {
                "filter_provider_id": "chat-main",
                "enable_jev_filter": True,
                "jev_filter_provider_id": "jev-main",
            }
        }
    )

    assert config.enable_jev_filter is True
    assert config.jev_filter_provider_id == "jev-main"
    # 原有聊天模型配置不受影响
    assert config.filter_provider_id == "chat-main"


def test_config_accepts_flat_jev_filter_options_and_normalizes_blank_id():
    config = PluginConfig.create_from_config(
        {
            "enable_jev_filter": True,
            "jev_filter_provider_id": "  ",
        }
    )

    assert config.enable_jev_filter is True
    # 留空表示使用 AstrBot 当前默认判断提供商
    assert config.jev_filter_provider_id is None
