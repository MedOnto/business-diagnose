"""LLM 线程池 - 隔离阻塞调用，监控利用率

架构师方案 13.2 + 参考项目 P2 优化：
- LLM 调用是阻塞 IO，必须独立线程池隔离
- 实时监控利用率（active/max）
- 满载时降级为同步等待或快速失败
"""
from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Optional

from loguru import logger

from utils.config import settings
from utils.llm_client import LLMResponse, get_llm_client


# ============================================================
# 监控指标
# ============================================================

@dataclass
class ExecutorStats:
    """线程池监控指标"""
    max_workers: int = 0
    active_workers: int = 0
    pending_tasks: int = 0
    completed_tasks: int = 0
    failed_tasks: int = 0
    total_latency_ms: int = 0
    utilization: float = 0.0  # active / max

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_workers": self.max_workers,
            "active_workers": self.active_workers,
            "pending_tasks": self.pending_tasks,
            "completed_tasks": self.completed_tasks,
            "failed_tasks": self.failed_tasks,
            "total_latency_ms": self.total_latency_ms,
            "utilization": round(self.utilization, 4),
        }


# ============================================================
# LLM 线程池执行器
# ============================================================

class LLMExecutor:
    """LLM 专用线程池

    用法（同步）：
        executor = get_llm_executor()
        resp = executor.submit_sync(llm_client.complete, prompt="...")

    用法（异步）：
        resp = await executor.submit_async(llm_client.complete, prompt="...")
    """

    def __init__(self, max_workers: Optional[int] = None):
        self.max_workers = max_workers or settings.LLM_MAX_WORKERS
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="llm-worker",
        )
        self._lock = threading.Lock()
        self._active = 0
        self._completed = 0
        self._failed = 0
        self._total_latency_ms = 0

    # -------- 同步提交 --------

    def submit_sync(self, fn: Callable, *args: Any, **kwargs: Any) -> Any:
        """同步提交任务（阻塞至完成）"""
        future = self._executor.submit(self._wrapped, fn, *args, **kwargs)
        return future.result()

    # -------- 异步提交 --------

    async def submit_async(self, fn: Callable, *args: Any, **kwargs: Any) -> Any:
        """异步提交任务（返回 awaitable）"""
        loop = asyncio.get_event_loop()
        future = self._executor.submit(self._wrapped, fn, *args, **kwargs)
        return await loop.run_in_executor(None, future.result)

    def submit_fire_and_forget(self, fn: Callable, *args: Any, **kwargs: Any) -> Future:
        """提交任务但不等待（fire-and-forget）"""
        return self._executor.submit(self._wrapped, fn, *args, **kwargs)

    # -------- 便捷方法 --------

    def chat_sync(
        self,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> LLMResponse:
        """同步对话"""
        client = get_llm_client()
        return self.submit_sync(client.chat, messages, **kwargs)

    async def chat_async(
        self,
        messages: list[dict[str, str]],
        **kwargs: Any,
    ) -> LLMResponse:
        """异步对话"""
        client = get_llm_client()
        return await self.submit_async(client.chat, messages, **kwargs)

    def complete_sync(self, prompt: str, **kwargs: Any) -> LLMResponse:
        """同步单轮 prompt"""
        client = get_llm_client()
        return self.submit_sync(client.complete, prompt, **kwargs)

    # -------- 监控 --------

    def stats(self) -> ExecutorStats:
        """获取线程池监控指标"""
        with self._lock:
            util = (self._active / self.max_workers) if self.max_workers else 0.0
            return ExecutorStats(
                max_workers=self.max_workers,
                active_workers=self._active,
                pending_tasks=self._executor._work_queue.qsize() if hasattr(self._executor, "_work_queue") else 0,  # type: ignore
                completed_tasks=self._completed,
                failed_tasks=self._failed,
                total_latency_ms=self._total_latency_ms,
                utilization=util,
            )

    def shutdown(self, wait: bool = True) -> None:
        """关闭线程池"""
        self._executor.shutdown(wait=wait)

    # -------- 内部 --------

    def _wrapped(self, fn: Callable, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            self._active += 1
        t0 = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
            with self._lock:
                self._completed += 1
                self._total_latency_ms += int((time.perf_counter() - t0) * 1000)
            return result
        except Exception as e:
            with self._lock:
                self._failed += 1
            logger.error(f"LLM 线程池任务失败: {e}")
            raise
        finally:
            with self._lock:
                self._active -= 1


# ============================================================
# 单例
# ============================================================

_llm_executor: Optional[LLMExecutor] = None
_lock = threading.Lock()


def get_llm_executor() -> LLMExecutor:
    """获取 LLM 线程池单例"""
    global _llm_executor
    if _llm_executor is None:
        with _lock:
            if _llm_executor is None:
                _llm_executor = LLMExecutor()
                logger.info(f"LLM 线程池已启动: max_workers={_llm_executor.max_workers}")
    return _llm_executor


def shutdown_llm_executor() -> None:
    """关闭线程池（应用退出时调用）"""
    global _llm_executor
    if _llm_executor is not None:
        _llm_executor.shutdown(wait=False)
        _llm_executor = None
