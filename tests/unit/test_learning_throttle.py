"""学习链路节流（LearningBatchThrottle）与闸门批量遥测的单元测试。

覆盖验收要求：

1. 窗口内合并消费 —— 同一分组的多条增量合并成一次批量写入；
2. 消费后清理 —— flush 之后待写桶被清空，不会重复写；
3. 不丢数据 —— 写入失败保留待写数据，停机时做最后一次 flush；
4. 行为一致性 —— 未开启节流时闸门仍走逐条写入的原始路径。
"""

import asyncio
import importlib.util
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


def _load_module(dotted: str, relative_path: str):
    """按文件路径加载模块，绕开重型包的 __init__（沙箱缺 astrbot/sqlalchemy）。"""
    package_name, _, leaf = dotted.rpartition(".")
    package_dir = PACKAGE_ROOT / Path(*package_name.split(".")[1:])
    package = types.ModuleType(package_name)
    package.__path__ = [str(package_dir)]
    sys.modules[package_name] = package
    spec = importlib.util.spec_from_file_location(dotted, str(PACKAGE_ROOT / relative_path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[dotted] = module
    spec.loader.exec_module(module)
    return module


def _install_models_orm_stub():
    """伪造 models.orm，避免 sqlalchemy 依赖。"""
    fake_orm = types.ModuleType("astrbot_plugin_self_learning.models.orm")

    class _Table:
        __table__ = None
        stat_date = None
        group_id = None
        id = None

    for name in ("BotMood", "EmotionProfile", "LearningGateDailyStat", "UserAffection"):
        setattr(fake_orm, name, _Table)
    models_pkg = types.ModuleType("astrbot_plugin_self_learning.models")
    models_pkg.__path__ = [str(PACKAGE_ROOT / "models")]
    sys.modules["astrbot_plugin_self_learning.models"] = models_pkg
    sys.modules["astrbot_plugin_self_learning.models.orm"] = fake_orm


_install_models_orm_stub()

throttle_module = _load_module(
    "astrbot_plugin_self_learning.services.learning.learning_throttle",
    "services/learning/learning_throttle.py",
)
LearningBatchThrottle = throttle_module.LearningBatchThrottle

gate_module = _load_module(
    "astrbot_plugin_self_learning.services.state.emotion_learning_gate",
    "services/state/emotion_learning_gate.py",
)
EmotionLearningGate = gate_module.EmotionLearningGate


class _RecordingWriter:
    """记录每次批量写入内容的替身。"""

    def __init__(self, fail_times: int = 0):
        self.batches = []
        self.fail_times = fail_times

    async def __call__(self, batch):
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("模拟写入失败")
        self.batches.append(batch)
        return len(batch)

    @property
    def written_keys(self):
        return [key for batch in self.batches for key in batch]


def _run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------------------------
# 节流器
# --------------------------------------------------------------------------


def test_window_merges_same_key_into_one_write():
    """窗口内同一分组的增量合并成一次批量写入。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=30)
        for _ in range(5):
            await throttle.submit("2026-12-23|g1", {"accepted": 1, "total_score": 0.5})
        assert writer.batches == []
        assert throttle.pending_key_count == 1
        written = await throttle.flush()
        assert written == 1
        assert len(writer.batches) == 1
        delta = writer.batches[0]["2026-12-23|g1"]
        assert delta["accepted"] == 5
        assert delta["total_score"] == 2.5

    _run(scenario())


def test_flush_merges_multiple_keys_into_single_batch():
    """多个分组在同一个窗口里合并成一次写入调用。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=30)
        await throttle.submit("2026-12-23|g1", {"total_count": 1})
        await throttle.submit("2026-12-23|g2", {"total_count": 2})
        await throttle.submit("2026-12-24|g1", {"total_count": 3})
        await throttle.flush()
        assert len(writer.batches) == 1
        assert len(writer.batches[0]) == 3

    _run(scenario())


def test_flush_clears_consumed_buckets():
    """消费过的桶被清空，不会重复写入。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=30)
        await throttle.submit("k", {"total_count": 1})
        await throttle.flush()
        assert throttle.pending_key_count == 0
        await throttle.flush()
        assert len(writer.batches) == 1

    _run(scenario())


def test_flush_respects_max_keys_per_flush():
    """单次批量覆盖的分组数有上限，剩下的留到下一窗口。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=30, max_keys_per_flush=2)
        for index in range(5):
            await throttle.submit(f"k{index}", {"total_count": 1})
        written = await throttle.flush()
        assert written == 2
        assert throttle.pending_key_count == 3
        written = await throttle.flush()
        assert written == 2
        assert throttle.pending_key_count == 1
        written = await throttle.flush()
        assert written == 1
        assert throttle.pending_key_count == 0

    _run(scenario())


def test_failed_write_keeps_data_for_next_window():
    """写入失败时保留待写数据，不丢遥测。"""

    async def scenario():
        writer = _RecordingWriter(fail_times=1)
        throttle = LearningBatchThrottle(writer, window_seconds=30)
        await throttle.submit("k", {"total_count": 2})
        assert await throttle.flush() == 0
        assert throttle.pending_key_count == 1
        assert await throttle.flush() == 1
        assert writer.batches[0]["k"]["total_count"] == 2

    _run(scenario())


def test_stop_flushes_remaining_data():
    """停机时做最后一次 flush，不丢数据。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=30)
        await throttle.start()
        await throttle.submit("k", {"total_count": 7})
        await throttle.stop()
        assert len(writer.batches) == 1
        assert writer.batches[0]["k"]["total_count"] == 7
        assert throttle.pending_key_count == 0

    _run(scenario())


def test_submit_after_stop_writes_immediately():
    """停机后提交的数据直接落库，不会滞留。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=30)
        await throttle.stop()
        await throttle.submit("k", {"total_count": 4})
        assert len(writer.batches) == 1
        assert writer.batches[0]["k"]["total_count"] == 4

    _run(scenario())


def test_timer_flushes_after_window_elapsed():
    """窗口到达后定时器自动合并消费。"""

    async def scenario():
        writer = _RecordingWriter()
        throttle = LearningBatchThrottle(writer, window_seconds=0.05)
        await throttle.start()
        await throttle.submit("k", {"total_count": 2})
        for _ in range(40):
            if writer.batches:
                break
            await asyncio.sleep(0.02)
        await throttle.stop()
        assert writer.batches, "窗口内应自动 flush 一次"
        assert writer.batches[0]["k"]["total_count"] == 2

    _run(scenario())


# --------------------------------------------------------------------------
# 闸门接线
# --------------------------------------------------------------------------


class _FakeBatcher:

    def __init__(self):
        self.items = []

    async def submit(self, key, delta):
        self.items.append((key, delta))


def _make_gate(batcher=None):
    config = SimpleNamespace(enable_emotion_learning_gate=True, emotion_gate_threshold=0.3)
    return EmotionLearningGate(
        config=config, database_manager=None, affection_manager=None, batcher=batcher
    )


def test_gate_routes_telemetry_to_batcher():
    """注入节流器后，闸门把遥测交给批量写入而不是逐条落库。"""

    async def scenario():
        batcher = _FakeBatcher()
        gate = _make_gate(batcher)
        result = await gate.evaluate_and_record("g1", "u1", "今天真开心")
        assert result["enabled"] is True
        assert len(batcher.items) == 1
        key, delta = batcher.items[0]
        assert key[1] == "g1"
        assert delta["total_count"] == 1
        assert delta["accepted"] + delta["skipped"] == 1
        assert set(delta["factor_sum"]) == {"affection", "sentiment", "mood", "stability"}

    _run(scenario())


def test_gate_without_batcher_keeps_inline_write_path():
    """未注入节流器时闸门仍走原来的逐条写入路径。"""

    async def scenario():
        gate = _make_gate(None)
        assert gate._batcher is None
        result = await gate.evaluate_and_record("g1", "u1", "普通消息")
        assert result["enabled"] is True

    _run(scenario())


def test_gate_batcher_can_be_injected_later():
    """节流器可以在闸门创建之后再注入（生命周期装配顺序不受限）。"""

    async def scenario():
        gate = _make_gate(None)
        batcher = _FakeBatcher()
        gate.set_batcher(batcher)
        await gate.evaluate_and_record("g1", "u1", "普通消息")
        assert len(batcher.items) == 1

    _run(scenario())


# --------------------------------------------------------------------------
# 配置与装配
# --------------------------------------------------------------------------


def test_throttle_config_defaults_are_conservative():
    """新增配置项默认值保守：批量写入开启、窗口 30 秒、并发 1。"""
    from astrbot_plugin_self_learning.config import PluginConfig

    config = PluginConfig()
    assert config.enable_learning_telemetry_batching is True
    assert config.learning_batch_window_seconds == 30
    assert config.learning_batch_max_keys == 100
    assert config.learning_max_concurrent_tasks == 1


def test_throttle_config_can_be_disabled():
    """关闭批量写入后回到逐条写入的原始行为。"""
    from astrbot_plugin_self_learning.config import PluginConfig

    config = PluginConfig.create_from_config(
        {"Learning_Throttle_Settings": {"enable_learning_telemetry_batching": False}}
    )
    assert config.enable_learning_telemetry_batching is False


def test_lifecycle_wires_throttle_only_when_enabled():
    """生命周期按配置决定是否装配节流器，并在启停时启动/停止它。"""
    source = (PACKAGE_ROOT / "core" / "plugin_lifecycle.py").read_text(encoding="utf-8")
    assert "enable_learning_telemetry_batching" in source
    assert "LearningBatchThrottle" in source
    assert "p.emotion_gate.set_batcher" in source
    assert "await throttle.start()" in source
    assert "throttle.stop()" in source
