"""学习链路节流：把高频的同键增量按时间窗口合并成一次批量落库。

背景
----
学习流水线里存在一类「每条消息一次」的写入，例如情绪学习闸门的日统计
（learning_gate_daily_stats 表）。逐条提交会带来三个问题：

1. 消息高峰时数据库事务数与消息数同量级，CPU/IO 随群活跃度线性上升；
2. 每次提交都是「读-改-写 + commit」，并发消息之间会互相覆盖（丢计数）；
3. SQLite 后端每个 session 独立建连（NullPool），逐条写还会把建连开销
   乘上消息条数。

本模块提供与业务无关的节流器：

- submit() 只在内存里累加增量，消息热路径上不产生任何数据库往返；
- 后台定时器按窗口把累积的增量交给写入函数，一次事务写完所有 key；
- stop() 取消定时器并做最后一次 flush()，保证不丢数据。

配置项（Learning_Throttle_Settings）：

- enable_learning_telemetry_batching：总开关，关闭时退回逐条写入；
- learning_batch_window_seconds：批处理窗口（秒）；
- learning_batch_max_keys：单次批量写入最多覆盖的 key 数，超出的留到
  下一窗口，避免单次事务过大；
- learning_max_concurrent_tasks：同时在途的批量写入任务上限，默认 1
  （串行写入，保证日统计的读-改-写不会丢计数）。
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Dict, Hashable, Optional

from astrbot.api import logger

__all__ = ["LearningBatchThrottle", "BatchWriter"]

# 批量写入函数：接收 {key: 聚合增量}，返回写入的 key 数量
BatchWriter = Callable[[Dict[Hashable, Dict[str, Any]]], Awaitable[int]]


def _merge_delta(target: Dict[str, Any], delta: Dict[str, Any]) -> Dict[str, Any]:
    """把一次增量累加进聚合桶：数值相加、字典递归相加、其它类型后写覆盖。"""
    for name, value in (delta or {}).items():
        if isinstance(value, dict):
            bucket = target.get(name)
            if not isinstance(bucket, dict):
                bucket = {}
                target[name] = bucket
            _merge_delta(bucket, value)
        elif isinstance(value, bool):
            target[name] = int(target.get(name, 0)) + int(value)
        elif isinstance(value, (int, float)):
            current = target.get(name)
            if isinstance(current, (int, float)):
                target[name] = current + value
            else:
                target[name] = value
        else:
            target[name] = value
    return target


class LearningBatchThrottle:
    """按 key 聚合增量，按时间窗口批量提交。"""

    def __init__(
        self,
        writer: BatchWriter,
        *,
        window_seconds: float = 30.0,
        max_keys_per_flush: int = 100,
        max_concurrent_tasks: int = 1,
    ) -> None:
        self._writer = writer
        self._window = max(0.5, float(window_seconds))
        self._max_keys = max(1, int(max_keys_per_flush))
        self._max_concurrent = max(1, int(max_concurrent_tasks))
        self._pending: Dict[Hashable, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._flush_lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(self._max_concurrent)
        self._timer_task: Optional[asyncio.Task] = None
        self._closed = False
        self.flush_count = 0
        self.written_key_count = 0

    # ------ 状态 ------

    @property
    def pending_key_count(self) -> int:
        """当前等待落库的 key 数量。"""
        return len(self._pending)

    @property
    def window_seconds(self) -> float:
        return self._window

    # ------ 生命周期 ------

    async def start(self) -> None:
        """启动后台定时器。"""
        if self._timer_task is not None:
            return
        self._closed = False
        self._timer_task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """停止定时器并做最后一次 flush（不丢数据）。"""
        self._closed = True
        task = self._timer_task
        self._timer_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        await self.flush()

    # ------ 提交 ------

    async def submit(self, key: Hashable, delta: Dict[str, Any]) -> None:
        """把一次增量累加到内存桶；不产生任何 IO。"""
        if self._closed:
            # 已经停机时直接落库，避免最后一段数据滞留
            await self._write_now({key: dict(delta or {})})
            return
        async with self._lock:
            bucket = self._pending.setdefault(key, {})
            _merge_delta(bucket, delta or {})

    # ------ 落库 ------

    async def flush(self) -> int:
        """把累积的增量批量落库，返回本次处理的 key 数量。"""
        async with self._flush_lock:
            async with self._lock:
                if not self._pending:
                    return 0
                keys = list(self._pending.keys())[: self._max_keys]
                batch = {key: self._pending.pop(key) for key in keys}
            return await self._write_now(batch)

    async def _write_now(self, batch: Dict[Hashable, Dict[str, Any]]) -> int:
        if not batch:
            return 0
        async with self._semaphore:
            try:
                await self._writer(batch)
            except Exception as exc:
                logger.warning(
                    f"[学习节流] 批量写入失败，保留待写数据等待下一窗口: "
                    f"{type(exc).__name__}: {exc}"
                )
                async with self._lock:
                    for key, delta in batch.items():
                        bucket = self._pending.setdefault(key, {})
                        _merge_delta(bucket, delta)
                return 0
        self.flush_count += 1
        self.written_key_count += len(batch)
        return len(batch)

    async def _run(self) -> None:
        while not self._closed:
            try:
                await asyncio.sleep(self._window)
                await self.flush()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(f"[学习节流] 定时批量写入失败: {exc}")
