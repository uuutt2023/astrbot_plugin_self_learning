"""跨插件服务委托的单元测试。

覆盖验收要求的三类场景：

1. 委托关闭 —— 行为与 main 分支一致（读本地数据、走本地判断）。
2. 委托开启且服务可用 —— 数据来源与判断结果切换为协作方服务。
3. 委托开启但服务不可用 —— 回退到本地逻辑且不抛异常。

另含契约归一化、组件声明与配置读取的回归。
"""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))
if str(PACKAGE_ROOT / "tests" / "unit") not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT / "tests" / "unit"))

from _offline_stubs import install as install_offline_stubs

install_offline_stubs()

from astrbot_plugin_self_learning.collab.emotion_state import (  # noqa: E402
    EMOTION_STATE_SERVICE_ID,
    normalize_affection,
    normalize_mood,
)
from astrbot_plugin_self_learning.collab.reply_judge import (  # noqa: E402
    REPLY_JUDGE_SERVICE_ID,
    normalize_verdict,
)
from astrbot_plugin_self_learning.services.integration.delegation import (  # noqa: E402
    EmotionDelegate,
    ReplyJudgeDelegate,
    ServiceDelegationHost,
)
from astrbot_plugin_self_learning.services.integration.delegation.reply import (  # noqa: E402
    resolve_should_reply,
)
from astrbot_plugin_self_learning.services.social.social_context_injector import (  # noqa: E402
    SocialContextInjector,
)

EMOTION_PLUGIN = "foorgange/astrbot_plugin_emotionai_pro"
# 宿主的插件 ID = metadata.yaml 的 author/name 转小写，因此这里必须全小写；
# 写成 "kawayiYokami/..." 会被 requires_services 判为 Invalid plugin ID。
REPLY_PLUGIN = "kawayiyokami/astrbot_plugin_angel_heart"


# --------------------------------------------------------------------------
# 替身
# --------------------------------------------------------------------------


class _FakeServiceRegistry:
    """模拟宿主的插件服务注册表。"""

    def __init__(self, services=None):
        self.services = dict(services or {})
        self.attached = []
        self.required = []

    async def require(self, plugin_id, service_id, *, timeout=5):
        key = f"{plugin_id}:{service_id}"
        self.required.append((plugin_id, service_id, timeout))
        if key not in self.services:
            from astrbot.api.star import ServiceUnavailableError

            raise ServiceUnavailableError(f"Plugin service {key!r} is unavailable")
        return self.services[key]

    def probe(self, plugin_id, service_id):
        return f"{plugin_id}:{service_id}" in self.services

    def attach(self, component):
        self.attached.append(component)
        return None


class _FakeEmotionService:
    """emotionai_pro 侧的 mock 服务。"""

    def __init__(self):
        self.calls = []

    async def get_affection(self, user_id, *, group_id=""):
        self.calls.append(("get_affection", user_id, group_id))
        return {
            "affection_level": 88,
            "max_affection": 100,
            "rank": "top",
            "intimacy": 30,
            "stage": "close",
        }

    async def get_mood(self, *, group_id=""):
        self.calls.append(("get_mood", group_id))
        return {"type": "calm", "intensity": 0.4, "description": "平静"}


class _FakeReplyService:
    """angel_heart 侧的 mock 服务。"""

    def __init__(self, should_reply=True):
        self.calls = []
        self._should_reply = should_reply

    async def judge_reply(self, *, group_id, user_id, message, is_group):
        self.calls.append((group_id, user_id, message, is_group))
        return {
            "should_reply": self._should_reply,
            "reply_target": "someone",
            "reply_strategy": "必须回应",
            "reason": "被点名",
            "confidence": 0.8,
        }


class _LocalDB:
    """本地数据库替身。"""

    def __init__(self):
        self.calls = []

    async def get_user_affection(self, group_id, user_id):
        self.calls.append((group_id, user_id))
        return {"affection_level": 42, "max_affection": 100, "rank": "local"}


class _LocalMoodManager:
    """本地情绪管理器替身。"""

    def __init__(self):
        self.calls = []

    async def get_current_mood(self, group_id):
        self.calls.append(group_id)
        return {"type": "happy", "intensity": 0.9, "description": "开心"}


def _context(services=None):
    """构造带插件服务注册表的最小上下文。"""
    return SimpleNamespace(service=_FakeServiceRegistry(services))


def _injector(db=None, mood_manager=None, delegate=None):
    """构造社交上下文注入器。"""
    return SocialContextInjector(
        database_manager=db or _LocalDB(),
        affection_manager=object(),
        mood_manager=mood_manager or _LocalMoodManager(),
        config=None,
        emotion_delegate=delegate,
    )


def _config(**overrides):
    """构造委托配置。"""
    base = {
        "enable_emotion_delegation": False,
        "emotion_service_provider": "",
        "emotion_service_id": EMOTION_STATE_SERVICE_ID,
        "enable_reply_judge_delegation": False,
        "reply_judge_service_provider": "",
        "reply_judge_service_id": REPLY_JUDGE_SERVICE_ID,
        "collaboration_fallback_timeout": 3.0,
    }
    base.update(overrides)
    return base


# --------------------------------------------------------------------------
# 1. 契约归一化
# --------------------------------------------------------------------------


def test_normalize_affection_accepts_synonym_keys():
    """协作方用 favor / value 等同义键时也能正确归一化。"""
    snapshot = normalize_affection({"favor": 70, "max": 100, "ranking": "second"})
    assert snapshot is not None
    assert snapshot["affection_level"] == 70
    assert snapshot["max_affection"] == 100
    assert snapshot["rank"] == "second"
    assert snapshot["source"] == "emotionai_pro"


def test_normalize_affection_rejects_unusable_payload():
    """没有可用好感度信息时返回 None，调用方据此回退。"""
    assert normalize_affection(None) is None
    assert normalize_affection({"note": "hello"}) is None
    assert normalize_affection("not-a-dict") is None


def test_normalize_mood_accepts_synonym_keys():
    """情绪归一化容忍 dominant_emotion / strength 等键。"""
    snapshot = normalize_mood({"dominant_emotion": "平静", "strength": 0.6})
    assert snapshot is not None
    assert snapshot["type"] == "平静"
    assert snapshot["intensity"] == 0.6


def test_normalize_verdict_requires_should_reply():
    """缺少 should_reply 的负载不能当成判断结果。"""
    assert normalize_verdict({"reason": "x"}) is None
    verdict = normalize_verdict({"should_reply": True, "strategy": "必须回应"})
    assert verdict is not None
    assert verdict["should_reply"] is True
    assert verdict["reply_strategy"] == "必须回应"


def test_service_ids_follow_astrbot_naming_rules():
    """服务 ID 必须是小写 kebab-case。"""
    import re

    pattern = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
    assert pattern.match(EMOTION_STATE_SERVICE_ID)
    assert pattern.match(REPLY_JUDGE_SERVICE_ID)


# --------------------------------------------------------------------------
# 2. 委托关闭 —— 回归
# --------------------------------------------------------------------------


def test_delegation_disabled_keeps_local_data_source():
    """委托关闭时好感度仍来自本地数据库，且不触发任何服务调用。"""
    db = _LocalDB()
    injector = _injector(db=db)
    text = asyncio.run(injector._format_affection_context("g1", "u1"))
    assert text is not None
    assert "42/100" in text
    assert db.calls == [("g1", "u1")]


def test_delegation_disabled_keeps_local_mood():
    """委托关闭时情绪仍来自本地管理器。"""
    mood = _LocalMoodManager()
    injector = _injector(mood_manager=mood)
    text = asyncio.run(injector._format_mood_context("g1"))
    assert text is not None
    assert "开心" in text
    assert mood.calls == ["g1"]


def test_delegation_disabled_keeps_local_reply_judgement():
    """委托关闭时不产生任何判断结论，调用方走本地逻辑。"""
    should_reply, verdict = asyncio.run(
        resolve_should_reply(
            None, group_id="g1", user_id="u1", message="hi", is_group=True
        )
    )
    assert should_reply is None
    assert verdict is None


def test_host_reports_disabled_when_config_off():
    """默认配置下两个委托都是关闭状态。"""
    host = ServiceDelegationHost(_context(), _config())
    host.setup()
    assert host.emotion.enabled is False
    assert host.reply.enabled is False
    status = host.status()
    assert status["emotion_enabled"] is False
    assert status["reply_enabled"] is False


# --------------------------------------------------------------------------
# 3. 委托开启且服务可用
# --------------------------------------------------------------------------


def test_emotion_delegation_uses_service_data():
    """委托开启且服务可用时，好感度来自协作方而非本地数据库。"""
    service = _FakeEmotionService()
    context = _context({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": service})
    host = ServiceDelegationHost(
        context,
        _config(enable_emotion_delegation=True, emotion_service_provider=EMOTION_PLUGIN),
    )
    host.setup()
    assert host.emotion.enabled is True

    db = _LocalDB()
    injector = _injector(db=db, delegate=host.emotion)
    text = asyncio.run(injector._format_affection_context("g1", "u1"))
    assert text is not None
    assert "88/100" in text
    assert "42/100" not in text
    assert db.calls == []


def test_emotion_delegation_uses_service_mood():
    """委托开启且服务可用时，Bot 情绪来自协作方。"""
    service = _FakeEmotionService()
    context = _context({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": service})
    host = ServiceDelegationHost(
        context,
        _config(enable_emotion_delegation=True, emotion_service_provider=EMOTION_PLUGIN),
    )
    host.setup()

    mood = _LocalMoodManager()
    injector = _injector(mood_manager=mood, delegate=host.emotion)
    text = asyncio.run(injector._format_mood_context("g1"))
    assert text is not None
    assert "平静" in text
    assert "开心" not in text
    assert mood.calls == []


def test_reply_judgement_delegation_uses_service_verdict():
    """委托开启且服务可用时，是否回复由协作方决定。"""
    service = _FakeReplyService(should_reply=False)
    context = _context({f"{REPLY_PLUGIN}:{REPLY_JUDGE_SERVICE_ID}": service})
    host = ServiceDelegationHost(
        context,
        _config(
            enable_reply_judge_delegation=True,
            reply_judge_service_provider=REPLY_PLUGIN,
        ),
    )
    host.setup()

    should_reply, verdict = asyncio.run(
        resolve_should_reply(
            host.reply,
            group_id="g1",
            user_id="u1",
            message="hi",
            is_group=True,
        )
    )
    assert should_reply is False
    assert verdict is not None
    assert verdict["reply_strategy"] == "必须回应"
    assert service.calls == [("g1", "u1", "hi", True)]


# --------------------------------------------------------------------------
# 4. 委托开启但服务不可用 —— 回退
# --------------------------------------------------------------------------


def test_service_unavailable_falls_back_to_local_affection():
    """服务不可用时回退到本地数据库，且不抛异常。"""
    context = _context()  # 没有任何已注册服务
    host = ServiceDelegationHost(
        context,
        _config(enable_emotion_delegation=True, emotion_service_provider=EMOTION_PLUGIN),
    )
    host.setup()

    db = _LocalDB()
    injector = _injector(db=db, delegate=host.emotion)
    text = asyncio.run(injector._format_affection_context("g1", "u1"))
    assert text is not None
    assert "42/100" in text
    assert db.calls == [("g1", "u1")]


def test_service_unavailable_falls_back_to_local_mood():
    """服务不可用时回退到本地情绪管理器。"""
    context = _context()
    host = ServiceDelegationHost(
        context,
        _config(enable_emotion_delegation=True, emotion_service_provider=EMOTION_PLUGIN),
    )
    host.setup()

    mood = _LocalMoodManager()
    injector = _injector(mood_manager=mood, delegate=host.emotion)
    text = asyncio.run(injector._format_mood_context("g1"))
    assert text is not None
    assert "开心" in text


def test_service_unavailable_falls_back_to_local_reply_judgement():
    """服务不可用时不给判断结论，调用方走本地逻辑。"""
    context = _context()
    host = ServiceDelegationHost(
        context,
        _config(
            enable_reply_judge_delegation=True,
            reply_judge_service_provider=REPLY_PLUGIN,
        ),
    )
    host.setup()

    should_reply, verdict = asyncio.run(
        resolve_should_reply(
            host.reply,
            group_id="g1",
            user_id="u1",
            message="hi",
            is_group=True,
        )
    )
    assert should_reply is None
    assert verdict is None


def test_service_raising_exception_does_not_break_main_flow():
    """协作方抛异常时委托返回 None，主流程不受影响。"""

    class _Broken:
        async def get_affection(self, user_id, *, group_id=""):
            raise RuntimeError("boom")

        async def get_mood(self, *, group_id=""):
            raise RuntimeError("boom")

    context = _context({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _Broken()})
    host = ServiceDelegationHost(
        context,
        _config(enable_emotion_delegation=True, emotion_service_provider=EMOTION_PLUGIN),
    )
    host.setup()

    db = _LocalDB()
    injector = _injector(db=db, delegate=host.emotion)
    text = asyncio.run(injector._format_affection_context("g1", "u1"))
    assert text is not None
    assert "42/100" in text


def test_service_timeout_falls_back():
    """协作方超时后回退，不阻塞主流程。"""
    import time as _time

    class _Slow:
        async def get_affection(self, user_id, *, group_id=""):
            await asyncio.sleep(0.5)
            return {"affection_level": 99}

    context = _context({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _Slow()})
    host = ServiceDelegationHost(
        context,
        _config(
            enable_emotion_delegation=True,
            emotion_service_provider=EMOTION_PLUGIN,
            collaboration_fallback_timeout=0.1,
        ),
    )
    host.setup()

    db = _LocalDB()
    injector = _injector(db=db, delegate=host.emotion)
    started = _time.perf_counter()
    text = asyncio.run(injector._format_affection_context("g1", "u1"))
    elapsed = _time.perf_counter() - started
    assert text is not None
    assert "42/100" in text
    assert elapsed < 0.45


# --------------------------------------------------------------------------
# 5. 组件声明与 attach
# --------------------------------------------------------------------------


def test_attach_declares_components_for_enabled_delegations():
    """开启委托后组件被交给宿主托管。"""
    context = _context()
    host = ServiceDelegationHost(
        context,
        _config(
            enable_emotion_delegation=True,
            emotion_service_provider=EMOTION_PLUGIN,
            enable_reply_judge_delegation=True,
            reply_judge_service_provider=REPLY_PLUGIN,
        ),
    )
    host.setup()
    components = host.attach()
    assert len(components) == 2
    assert len(context.service.attached) == 2
    for component in components:
        requirements = getattr(component, "__astrbot_service_requirements__", ())
        assert requirements
        assert requirements[0].plugin_id in (EMOTION_PLUGIN, REPLY_PLUGIN)


def test_provider_id_is_normalized_to_lowercase():
    """配置里写成大小写混合时，绑定用的插件 ID 会被归一化成小写。

    宿主的插件 ID 由 metadata.yaml 的 author/name 转小写生成，且
    requires_services 会拒绝含大写字母的 ID；不归一化就会直接绑定失败。
    """
    context = _context()
    host = ServiceDelegationHost(
        context,
        _config(
            enable_emotion_delegation=True,
            emotion_service_provider="FooRGange/AstrBot_Plugin_EmotionAI_Pro",
            enable_reply_judge_delegation=True,
            reply_judge_service_provider="kawayiYokami/astrbot_plugin_angel_heart",
        ),
    )
    host.setup()
    components = host.attach()
    assert len(components) == 2
    plugin_ids = {
        requirement.plugin_id
        for component in components
        for requirement in getattr(component, "__astrbot_service_requirements__", ())
    }
    assert plugin_ids == {
        "foorgange/astrbot_plugin_emotionai_pro",
        "kawayiyokami/astrbot_plugin_angel_heart",
    }


def test_mixed_case_provider_still_reaches_the_service():
    """provider 写成大小写混合时，仍然能命中协作方服务。"""
    service = _FakeReplyService()
    context = _context({f"{REPLY_PLUGIN}:{REPLY_JUDGE_SERVICE_ID}": service})
    host = ServiceDelegationHost(
        context,
        _config(
            enable_reply_judge_delegation=True,
            reply_judge_service_provider="kawayiYokami/astrbot_plugin_angel_heart",
        ),
    )
    host.setup()
    assert host.reply_provider == REPLY_PLUGIN
    assert host.reply.client.plugin_id == REPLY_PLUGIN
    should_reply, verdict = asyncio.run(
        resolve_should_reply(
            host.reply, group_id="g1", user_id="u1", message="hi", is_group=True
        )
    )
    assert should_reply is True
    assert service.calls == [("g1", "u1", "hi", True)]

def test_attach_is_noop_when_delegations_disabled():
    """委托关闭时不 attach 任何组件。"""
    context = _context()
    host = ServiceDelegationHost(context, _config())
    host.setup()
    assert host.attach() == []
    assert context.service.attached == []


def test_invalid_provider_id_does_not_break_attach():
    """插件 ID 非法时只跳过该组件，不抛异常。"""
    context = _context()
    host = ServiceDelegationHost(
        context,
        _config(
            enable_emotion_delegation=True,
            emotion_service_provider="not-a-valid-plugin-id",
        ),
    )
    host.setup()
    components = host.attach()
    assert components == []


# --------------------------------------------------------------------------
# 6. 配置
# --------------------------------------------------------------------------


def test_conf_schema_declares_delegation_group():
    """协作配置项挂在「功能融合」组下，且默认全部关闭。"""
    schema = json.loads((PACKAGE_ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
    # 协作配置不再单开顶级组，统一叠在原有耦合功能（功能融合）模块下
    assert "Collaboration_Settings" not in schema
    group = schema["Integration_Settings"]
    items = group["items"]
    assert items["enable_emotion_delegation"]["default"] is False
    assert items["enable_reply_judge_delegation"]["default"] is False
    assert items["emotion_service_provider"]["default"] == ""
    assert items["reply_judge_service_provider"]["default"] == ""
    assert items["emotion_service_id"]["default"] == EMOTION_STATE_SERVICE_ID
    assert items["reply_judge_service_id"]["default"] == REPLY_JUDGE_SERVICE_ID
    assert items["collaboration_fallback_timeout"]["default"] == 3
    # 原有耦合功能项不受影响
    assert items["delegate_memory_to_livingmemory"]["default"] is True
    assert items["livingmemory_plugin_name"]["default"] == "LivingMemory"


def test_plugin_config_reads_delegation_section():
    """PluginConfig 从协作配置组读取联动开关。"""
    from astrbot_plugin_self_learning.config import PluginConfig

    config = PluginConfig.create_from_config(
        {
            "Integration_Settings": {
                "enable_emotion_delegation": True,
                "emotion_service_provider": EMOTION_PLUGIN,
                "enable_reply_judge_delegation": True,
                "reply_judge_service_provider": REPLY_PLUGIN,
                "collaboration_fallback_timeout": 2,
            }
        }
    )
    assert config.enable_emotion_delegation is True
    assert config.emotion_service_provider == EMOTION_PLUGIN
    assert config.enable_reply_judge_delegation is True
    assert config.reply_judge_service_provider == REPLY_PLUGIN
    assert config.collaboration_fallback_timeout == 2


def test_plugin_config_defaults_keep_delegation_off():
    """未配置时联动保持关闭，且原有配置项语义不变。"""
    from astrbot_plugin_self_learning.config import PluginConfig

    config = PluginConfig.create_from_config({})
    assert config.enable_emotion_delegation is False
    assert config.enable_reply_judge_delegation is False
    assert config.enable_affection_system is True
    assert config.include_affection_info is True
    assert config.include_mood_info is True


def test_delegation_does_not_copy_collaborator_code():
    """本插件不得直接 import 或复制协作方实现。"""
    forbidden = ("astrbot_plugin_emotionai_pro", "astrbot_plugin_angel_heart")
    for path in (
        PACKAGE_ROOT / "collab" / "emotion_state.py",
        PACKAGE_ROOT / "collab" / "reply_judge.py",
        PACKAGE_ROOT / "services" / "integration" / "delegation" / "emotion.py",
        PACKAGE_ROOT / "services" / "integration" / "delegation" / "reply.py",
    ):
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert f"import {token}" not in text
            assert f"from {token}" not in text
