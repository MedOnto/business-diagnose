"""Token-bucket 限流 - RPM + TPM 双限流

v1 架构改造（2026-07-25 单 Agent 多 Skills 架构）：
- 异步令牌桶（async-safe）
- RPM（请求数/分钟）+ TPM（token 数/分钟）双维度
- 同步 / 异步 acquire 双接口
- enabled=False 时禁用（limit=0）

参考：https://en.wikipedia.org/wiki/Token_bucket
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Optional

from loguru import logger


class TokenBucket:
    """异步令牌桶

    Args:
        rate: 每秒补充令牌数（如 60 RPM → rate=1.0）
        capacity: 桶容量（最大令牌数）
    """

    def __init__(self, rate: float, capacity: int):
        self.rate = rate
        self.capacity = capacity
        self._tokens = float(capacity)
        self._last_refill = time.time()
        self._async_lock = asyncio.Lock()
        self._sync_lock = threading.Lock()

    def _refill(self) -> None:
        """补充令牌（按时间间隔）"""
        now = time.time()
        elapsed = now - self._last_refill
        if elapsed > 0:
            self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
            self._last_refill = now

    async def acquire(self, tokens: int = 1) -> bool:
        """异步获取令牌

        Args:
            tokens: 需要的令牌数

        Returns:
            True=获取成功 / False=获取失败（令牌不足）
        """
        async with self._async_lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    async def wait_and_acquire(
        self,
        tokens: int = 1,
        timeout: float = 30.0,
    ) -> bool:
        """等待直到令牌可用（或超时）

        Args:
            tokens: 需要的令牌数
            timeout: 最大等待时间（秒）

        Returns:
            True=获取成功 / False=超时
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            if await self.acquire(tokens):
                return True
            await asyncio.sleep(0.05)
        return False

    def acquire_sync(self, tokens: int = 1) -> bool:
        """同步获取令牌（用于同步 LLMClient.chat）

        Args:
            tokens: 需要的令牌数

        Returns:
            True=获取成功 / False=获取失败
        """
        with self._sync_lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    def release(self, tokens: int = 1) -> None:
        """释放令牌（用于获取失败时回滚 request token）"""
        with self._sync_lock:
            self._tokens = min(self.capacity, self._tokens + tokens)

    def stats(self) -> dict:
        """当前桶状态"""
        with self._sync_lock:
            self._refill()
            return {
                "tokens": round(self._tokens, 2),
                "capacity": self.capacity,
                "rate_per_sec": self.rate,
            }


class RateLimiter:
    """RPM + TPM 双限流器

    Args:
        rpm: 每分钟最大请求数（0 表示禁用）
        tpm: 每分钟最大 token 数（0 表示禁用）

    行为：
    - rpm=0 或 tpm=0 → enabled=False
    - acquire 需同时满足 RPM 和 TPM
    - 任一维度不足时整体拒绝
    """

    def __init__(self, rpm: int = 60, tpm: int = 100000):
        self.enabled = rpm > 0 or tpm > 0
        if not self.enabled:
            logger.warning("RateLimiter 已禁用（rpm=0 and tpm=0）")
            self.request_bucket = None
            self.token_bucket = None
            return

        # RPM: 60 → 1 req/sec
        # TPM: 100K → 1667 tokens/sec
        self.request_bucket = TokenBucket(rate=max(rpm, 0) / 60.0, capacity=max(rpm, 1))
        self.token_bucket = TokenBucket(rate=max(tpm, 0) / 60.0, capacity=max(tpm, 1))
        self._rpm = rpm
        self._tpm = tpm
        logger.info(f"RateLimiter 初始化: rpm={rpm} tpm={tpm} enabled={self.enabled}")

    async def acquire(self, prompt_tokens: int, completion_tokens: int) -> bool:
        """异步获取令牌（双限）

        Args:
            prompt_tokens: 输入 token 数
            completion_tokens: 输出 token 数

        Returns:
            True=获取成功 / False=获取失败
        """
        if not self.enabled:
            return True
        # 1. 先申请 request token
        if not await self.request_bucket.acquire(1):
            return False
        # 2. 再申请 token token
        total_tokens = prompt_tokens + completion_tokens
        if not await self.token_bucket.acquire(total_tokens):
            # 释放 request token（回滚）
            self.request_bucket.release(1)
            return False
        return True

    def acquire_sync(self, prompt_tokens: int, completion_tokens: int) -> bool:
        """同步获取令牌（双限，给 LLMClient.chat 用）

        Args:
            prompt_tokens: 输入 token 数
            completion_tokens: 输出 token 数

        Returns:
            True=获取成功 / False=获取失败
        """
        if not self.enabled:
            return True
        # 1. 先申请 request token
        if not self.request_bucket.acquire_sync(1):
            return False
        # 2. 再申请 token token
        total_tokens = prompt_tokens + completion_tokens
        if not self.token_bucket.acquire_sync(total_tokens):
            # 释放 request token
            self.request_bucket.release(1)
            return False
        return True

    def stats(self) -> dict:
        """当前限流状态"""
        if not self.enabled:
            return {"enabled": False}
        return {
            "enabled": True,
            "rpm_limit": self._rpm,
            "tpm_limit": self._tpm,
            "request_bucket": self.request_bucket.stats() if self.request_bucket else None,
            "token_bucket": self.token_bucket.stats() if self.token_bucket else None,
        }

    def reset(self) -> None:
        """重置桶（测试用）"""
        if not self.enabled:
            return
        self.request_bucket._tokens = self.request_bucket.capacity
        self.request_bucket._last_refill = time.time()
        self.token_bucket._tokens = self.token_bucket.capacity
        self.token_bucket._last_refill = time.time()


# ============================================================
# 全局单例
# ============================================================

_rate_limiter: Optional[RateLimiter] = None
_lock = threading.Lock()


def get_rate_limiter() -> RateLimiter:
    """获取 RateLimiter 单例（首次调用时初始化）"""
    global _rate_limiter
    if _rate_limiter is None:
        with _lock:
            if _rate_limiter is None:
                try:
                    from utils.config import settings
                    _rate_limiter = RateLimiter(
                        rpm=settings.LLM_RPM_LIMIT,
                        tpm=settings.LLM_TPM_LIMIT,
                    )
                except Exception as e:
                    logger.warning(f"RateLimiter 初始化失败，使用默认值: {e}")
                    _rate_limiter = RateLimiter(rpm=60, tpm=100000)
    return _rate_limiter


def reset_rate_limiter() -> None:
    """重置单例（测试用）"""
    global _rate_limiter
    _rate_limiter = None


__all__ = ["TokenBucket", "RateLimiter", "get_rate_limiter", "reset_rate_limiter"]
