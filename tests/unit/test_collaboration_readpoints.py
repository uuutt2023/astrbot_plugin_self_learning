"""跨插件协作读取点的单元测试。

本插件作为消费方时，情绪/好感度有四个读取点：

1. 提示词注入（services/social/social_context_injector.py）
2. /好感度 命令（services/commands/handlers.py）
3. 情绪面板协作状态（services/integration/delegation/status.py）
4. 好感度只读查询工具（affection_query.py，依赖 sqlalchemy，仅在完整环境运行）

三种协作状态都要覆盖：协作关闭（行为与未引入协作一致）、协作开启且服务可用
（读协作方服务）、协作开启但服务不可用 / 超时 / 抛异常（回退本地并记录日志）。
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
)
from astrbot_plugin_self_learning.services.commands.handlers import (  # noqa: E402
    PluginCommandHandlers,
)
from astrbot_plugin_self_learning.services.integration.delegation import (  # noqa: E402
    ServiceDelegationHost,
)
from astrbot_plugin_self_learning.services.integration.delegation.reader import (  # noqa: E402
    EmotionStateReader,
)
from astrbot_plugin_self_learning.services.integration.delegation.status import (  # noqa: E402
    collaboration_snapshot,
)

EMOTION_PLUGIN = "foorgange/astrbot_plugin_emotionai_pro"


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


class _BrokenEmotionService:
    """总是抛异常的协作方服务。"""

    def __init__(self):
        self.calls = 0

    async def get_affection(self, user_id, *, group_id=""):
        self.calls += 1
        raise RuntimeError("boom")

    async def get_mood(self, *, group_id=""):
        self.calls += 1
        raise RuntimeError("boom")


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


class _LocalAffectionManager:
    """本地好感度/情绪管理器替身（/好感度 命令用）。"""

    def __init__(self):
        self.mood_calls = []

    async def get_affection_status(self, group_id):
        return {
            "total_affection": 120,
            "max_total_affection": 1000,
            "user_count": 3,
            "top_users": [],
        }

    async def get_current_mood(self, group_id):
        self.mood_calls.append(group_id)
        return SimpleNamespace(
            mood_type=SimpleNamespace(value="happy"),
            intensity=0.9,
            description="开心",
        )

    async def ensure_mood_for_group(self, group_id):
        return await self.get_current_mood(group_id)


class _FakeEvent:
    """最小事件替身。"""

    def __init__(self, group_id="101", sender_id="90001"):
        self._group_id = group_id
        self._sender_id = sender_id
        self.role = "member"

    def get_group_id(self):
        return self._group_id

    def get_sender_id(self):
        return self._sender_id

    def plain_result(self, text):
        return text


def _context(services=None):
    return SimpleNamespace(service=_FakeServiceRegistry(services))


def _config(**overrides):
    base = {
        "enable_emotion_delegation": False,
        "emotion_service_provider": "",
        "emotion_service_id": EMOTION_STATE_SERVICE_ID,
        "enable_reply_judge_delegation": False,
        "reply_judge_service_provider": "",
        "reply_judge_service_id": "reply-judge",
        "collaboration_fallback_timeout": 3.0,
    }
    base.update(overrides)
    return base


def _host(services=None, **overrides):
    """构造开启情绪委托的协作宿主。"""
    host = ServiceDelegationHost(
        _context(services),
        _config(enable_emotion_delegation=True, emotion_service_provider=EMOTION_PLUGIN, **overrides),
    )
    host.setup()
    return host


async def _collect(generator):
    items = []
    async for item in generator:
        items.append(item)
    return items[-1] if items else ""


def _command_handler(collaboration=None, db=None, affection_manager=None):
    config = SimpleNamespace(
        enable_affection_system=True,
        enable_startup_random_mood=False,
        max_user_affection=100,
    )
    return PluginCommandHandlers(
        plugin_config=config,
        service_factory=None,
        message_collector=None,
        persona_manager=None,
        progressive_learning=None,
        affection_manager=affection_manager or _LocalAffectionManager(),
        temporary_persona_updater=None,
        db_manager=db or _LocalDB(),
        llm_adapter=None,
        collaboration=collaboration,
    )


# --------------------------------------------------------------------------
# 1. 统一读取器：关闭 / 可用 / 不可用
# --------------------------------------------------------------------------


def test_reader_uses_local_when_delegation_disabled():
    """协作关闭时读取器直接走本地数据源。"""
    local_calls = []

    async def local_affection(group_id, user_id):
        local_calls.append((group_id, user_id))
        return {"affection_level": 42}

    reader = EmotionStateReader(None, local_affection=local_affection)
    assert reader.delegated is False
    snapshot = asyncio.run(reader.get_affection("g1", "u1"))
    assert snapshot == {"affection_level": 42}
    assert local_calls == [("g1", "u1")]


def test_reader_prefers_service_when_available():
    """协作开启且服务可用时读取协作方数据。"""
    host = _host({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _FakeEmotionService()})

    async def local_affection(group_id, user_id):
        raise AssertionError("协作可用时不应回退本地")

    reader = EmotionStateReader(host.emotion, local_affection=local_affection)
    assert reader.delegated is True
    snapshot = asyncio.run(reader.get_affection("g1", "u1"))
    assert snapshot is not None
    assert snapshot["affection_level"] == 88
    assert snapshot["source"] == "emotionai_pro"


def test_reader_falls_back_to_local_when_service_unavailable():
    """协作开启但服务不可用时回退本地数据源。"""
    host = _host()  # 没有任何已注册服务

    local_calls = []

    async def local_affection(group_id, user_id):
        local_calls.append((group_id, user_id))
        return {"affection_level": 42}

    reader = EmotionStateReader(host.emotion, local_affection=local_affection)
    snapshot = asyncio.run(reader.get_affection("g1", "u1"))
    assert snapshot == {"affection_level": 42}
    assert local_calls == [("g1", "u1")]


# --------------------------------------------------------------------------
# 2. /好感度 命令
# --------------------------------------------------------------------------


def test_affection_command_uses_delegated_affection():
    """/好感度 命令在协作可用时读协作方的好感度与情绪。"""
    host = _host({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _FakeEmotionService()})
    db = _LocalDB()
    manager = _LocalAffectionManager()
    handler = _command_handler(collaboration=host, db=db, affection_manager=manager)

    text = asyncio.run(_collect(handler.affection_status(_FakeEvent())))
    assert "88/100" in text
    assert "42/100" not in text
    assert "平静" in text
    assert "开心" not in text
    assert db.calls == []
    assert manager.mood_calls == []


def test_affection_command_falls_back_to_local_when_service_unavailable():
    """协作服务不可用时 /好感度 命令回退本地数据。"""
    host = _host()
    db = _LocalDB()
    manager = _LocalAffectionManager()
    handler = _command_handler(collaboration=host, db=db, affection_manager=manager)

    text = asyncio.run(_collect(handler.affection_status(_FakeEvent())))
    assert "42/100" in text
    assert "88/100" not in text
    assert "开心" in text
    assert db.calls == [("101", "90001")]
    assert manager.mood_calls == ["101"]


def test_affection_command_without_collaboration_keeps_local_behaviour():
    """协作未接入时命令行为与未引入协作时完全一致。"""
    db = _LocalDB()
    manager = _LocalAffectionManager()
    handler = _command_handler(collaboration=None, db=db, affection_manager=manager)

    text = asyncio.run(_collect(handler.affection_status(_FakeEvent())))
    assert "42/100" in text
    assert "开心" in text
    assert db.calls == [("101", "90001")]


# --------------------------------------------------------------------------
# 3. 协作状态快照（情绪面板）
# --------------------------------------------------------------------------


def test_collaboration_snapshot_reports_bound_service():
    """面板快照给出协作开关、提供方与协作方当前心情。"""
    host = _host({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _FakeEmotionService()})
    snapshot = asyncio.run(collaboration_snapshot(host))
    assert snapshot["available"] is True
    assert snapshot["emotion"]["enabled"] is True
    assert snapshot["emotion"]["provider"] == EMOTION_PLUGIN
    assert snapshot["emotion"]["service_id"] == EMOTION_STATE_SERVICE_ID
    assert snapshot["reply"]["enabled"] is False
    assert snapshot["mood"]["type"] == "calm"


def test_collaboration_snapshot_handles_missing_host():
    """协作宿主缺失时给出可读说明而不是抛异常。"""
    snapshot = asyncio.run(collaboration_snapshot(None))
    assert snapshot["available"] is False
    assert snapshot["reason"]


# --------------------------------------------------------------------------
# 4. 熔断：连续失败后不再反复打远程
# --------------------------------------------------------------------------


def test_service_circuit_breaker_opens_after_repeated_failures():
    """连续失败达到阈值后进入冷却，冷却期内不再调用协作方。"""
    service = _BrokenEmotionService()
    host = _host({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": service})

    for _ in range(3):
        assert asyncio.run(host.emotion.fetch_affection("g1", "u1")) is None
    assert host.emotion.client.cooling is True
    assert host.emotion.client.consecutive_failures >= 3
    assert host.emotion.client.last_error

    calls_before = service.calls
    assert asyncio.run(host.emotion.fetch_affection("g1", "u1")) is None
    assert service.calls == calls_before  # 冷却期内不再打远程

    status = host.status()
    assert status["emotion_degraded"] is True
    assert status["emotion_last_error"]


# --------------------------------------------------------------------------
# 5. 配置兼容与 schema
# --------------------------------------------------------------------------


def test_legacy_collaboration_config_is_still_honoured():
    """旧分组名与旧字段名仍能被读取，升级不丢开关。"""
    from astrbot_plugin_self_learning.config import PluginConfig

    config = PluginConfig.create_from_config(
        {
            "Cross_Plugin_Delegation_Settings": {
                "enable_emotion_delegation": True,
                "emotion_service_provider": EMOTION_PLUGIN,
                "delegation_service_timeout": 2,
            }
        }
    )
    assert config.enable_emotion_delegation is True
    assert config.emotion_service_provider == EMOTION_PLUGIN
    assert config.collaboration_fallback_timeout == 2


def test_collaboration_schema_group_defaults_are_off():
    """协作配置默认全部关闭，超时默认 3 秒（挂在功能融合组下）。"""
    schema = json.loads(
        (PACKAGE_ROOT / "_conf_schema.json").read_text(encoding="utf-8")
    )
    group = schema["Integration_Settings"]
    items = group["items"]
    assert items["enable_emotion_delegation"]["default"] is False
    assert items["enable_reply_judge_delegation"]["default"] is False
    assert items["emotion_service_provider"]["default"] == ""
    assert items["reply_judge_service_provider"]["default"] == ""
    assert items["emotion_service_id"]["default"] == EMOTION_STATE_SERVICE_ID
    assert items["reply_judge_service_id"]["default"] == "reply-judge"
    assert items["collaboration_fallback_timeout"]["default"] == 3


def test_collaboration_timeout_default_is_three_seconds():
    """宿主默认超时为 3 秒（配置未显式给出时）。"""
    host = ServiceDelegationHost(_context(), _config())
    assert host.timeout == 3.0


# --------------------------------------------------------------------------
# 6. 不直连协作方内部实现
# --------------------------------------------------------------------------


def test_no_collaborator_internals_are_imported():
    """本插件不得 import 协作方模块或读取其数据文件。"""
    forbidden = ("astrbot_plugin_emotionai_pro", "astrbot_plugin_angel_heart")
    data_files = ("user_emotion_data.json", "global_mood.json")
    this_file = Path(__file__).resolve()
    for path in PACKAGE_ROOT.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        if path.resolve() == this_file:
            # 本文件自身包含这些字面量（断言用），跳过自扫描
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for token in forbidden:
            assert f"import {token}" not in text, path
            assert f"from {token}" not in text, path
        for token in data_files:
            assert token not in text, path


# --------------------------------------------------------------------------
# 7. 依赖 sqlalchemy 的读取点（完整环境运行）
# --------------------------------------------------------------------------


def test_affection_query_prefers_delegated_affection():
    """只读查询工具的单用户查询优先走协作方。"""
    pytest.importorskip("sqlalchemy")
    import astrbot_plugin_self_learning.affection_query as affection_query

    class _StubEvent:
        pass

    affection_query.AiocqhttpMessageEvent = _StubEvent

    host = _host({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _FakeEmotionService()})
    plugin = SimpleNamespace(
        db_manager=None,
        _shutting_down=False,
        plugin_config=SimpleNamespace(enable_affection_system=True),
        context=SimpleNamespace(get_config=lambda: {"admins_id": []}),
        service_delegation=host,
    )
    event = _StubEvent()
    event.role = "member"
    event.get_group_id = lambda: "101"
    event.get_sender_id = lambda: "90001"
    event.get_message_type = lambda: None

    result = asyncio.run(affection_query.query(plugin, event, mode="user"))
    assert result["status"] == "ok"
    assert result["user"]["affection_level"] == 88
    assert result["source"] == "emotionai_pro"


def test_emotion_board_includes_collaboration_section():
    """情绪面板给出协作状态区块。"""
    pytest.importorskip("sqlalchemy")
    from astrbot_plugin_self_learning.webui.services.emotion_board_service import (
        EmotionBoardService,
    )

    host = _host({f"{EMOTION_PLUGIN}:{EMOTION_STATE_SERVICE_ID}": _FakeEmotionService()})
    container = SimpleNamespace(
        database_manager=None,
        plugin_instance=SimpleNamespace(service_delegation=host),
    )
    board = asyncio.run(EmotionBoardService(container).get_board())
    assert board["collaboration"]["available"] is True
    assert board["collaboration"]["emotion"]["enabled"] is True
    assert board["collaboration"]["mood"]["type"] == "calm"
