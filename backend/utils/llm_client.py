"""LLM 客户端 - OpenAI 兼容接口

架构师方案 13.2 Agent/模型运营指标：
- LLM 不可用时降级为"规则结果 + 固定模板报告"
- 限流/重试/缓存/降级
- 全量 Prompt 留痕

v1 增强（2026-07-25 单 Agent 多 Skills 架构）：
- chat() 支持 audit_metadata（agent_id / skill_id / trace_id）
- 自动落库 audit_ai_generation 表
- token-bucket 限流（RPM + TPM）
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
from loguru import logger

from utils.config import settings


# ============================================================
# 响应数据结构
# ============================================================

@dataclass
class LLMResponse:
    """LLM 响应"""
    text: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    cached: bool = False
    error: Optional[str] = None
    rate_limited: bool = False  # v1 新增：是否被限流

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.text) and not self.rate_limited


# ============================================================
# LLM 客户端
# ============================================================

class LLMClient:
    """OpenAI 兼容 LLM 客户端

    特性：
    - 限流：单实例串行，外部用 LLMExecutor 控制并发
    - 重试：指数退避
    - 缓存：基于 prompt hash 的内存缓存
    - 降级：LLM 不可用时返回空响应，由上层走规则降级
    """

    def __init__(
        self,
        api_url: str = "",
        api_key: str = "",
        model: str = "",
        temperature: float = 0.3,
        max_tokens: int = 4096,
        timeout: float = 30.0,
        max_retries: int = 2,
    ):
        self.api_url = api_url or settings.LLM_API_URL
        self.api_key = api_key or settings.LLM_API_KEY
        self.model = model or settings.LLM_MODEL or "gpt-4o-mini"
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max_retries
        self._cache: dict[str, LLMResponse] = {}
        self._available: Optional[bool] = None if (self.api_url and self.api_key) else False

    @property
    def available(self) -> bool:
        return bool(self.api_url and self.api_key)

    # -------- 公开方法 --------

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        use_cache: bool = True,
        cache_key: Optional[str] = None,
        audit_metadata: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        """对话接口

        v1 增强：
        - audit_metadata: {"agent_id", "skill_id", "skill_intent", "trace_id"}
          传入时自动落库 audit_ai_generation 表
        - 限流检查：调 LLM 前先 acquire 令牌
        """
        # 0. 限流检查（v1 新增）
        try:
            from utils.token_bucket import get_rate_limiter
            rate_limiter = get_rate_limiter()
            # 估算 token（保守用 max_tokens 或消息长度）
            est_prompt = self._estimate_tokens(messages)
            est_completion = max_tokens or self.max_tokens
            if rate_limiter.enabled and not rate_limiter.acquire_sync(
                prompt_tokens=est_prompt, completion_tokens=est_completion
            ):
                logger.warning(
                    f"LLM 限流触发: agent={audit_metadata.get('agent_id') if audit_metadata else '?'} "
                    f"skill={audit_metadata.get('skill_id') if audit_metadata else '?'}"
                )
                # 限流时也写审计（status=RATE_LIMITED）
                if audit_metadata:
                    self._log_ai_generation(
                        audit_metadata=audit_metadata,
                        model=self.model,
                        latency_ms=0,
                        status="RATE_LIMITED",
                        error_message="RPM/TPM quota exceeded",
                    )
                return LLMResponse(error="RATE_LIMITED", rate_limited=True, model=self.model)
        except ImportError:
            pass  # token_bucket 不存在时不阻塞

        if not self.available:
            # 不可用时也写审计（status=ERROR）
            if audit_metadata:
                self._log_ai_generation(
                    audit_metadata=audit_metadata,
                    model=self.model,
                    latency_ms=0,
                    status="ERROR",
                    error_message="LLM 未配置（api_url/api_key 缺失）",
                )
            return LLMResponse(error="LLM 未配置（api_url/api_key 缺失）")

        # 缓存命中
        key = cache_key or self._cache_key(messages, temperature, max_tokens)
        if use_cache and key in self._cache:
            cached = self._cache[key]
            cached.cached = True
            # 缓存命中也写审计
            if audit_metadata:
                self._log_ai_generation(
                    audit_metadata=audit_metadata,
                    model=cached.model or self.model,
                    prompt_hash=key,
                    prompt_tokens=cached.prompt_tokens,
                    completion_tokens=cached.completion_tokens,
                    total_tokens=cached.prompt_tokens + cached.completion_tokens,
                    latency_ms=0,
                    status="CACHED",
                    cache_hit=1,
                )
            return cached

        # 重试
        last_err: Optional[str] = None
        t_start = time.perf_counter()
        for attempt in range(self.max_retries + 1):
            try:
                t0 = time.perf_counter()
                resp = self._call_http(messages, temperature, max_tokens)
                resp.latency_ms = int((time.perf_counter() - t0) * 1000)
                if use_cache and key:
                    self._cache[key] = resp
                # 成功时写审计
                if audit_metadata:
                    self._log_ai_generation(
                        audit_metadata=audit_metadata,
                        model=resp.model or self.model,
                        prompt_hash=key,
                        prompt_tokens=resp.prompt_tokens,
                        completion_tokens=resp.completion_tokens,
                        total_tokens=resp.prompt_tokens + resp.completion_tokens,
                        latency_ms=resp.latency_ms,
                        status="OK",
                    )
                return resp
            except httpx.HTTPStatusError as e:
                last_err = f"HTTP {e.response.status_code}: {e.response.text[:200]}"
                logger.warning(f"LLM 调用失败（attempt {attempt+1}）: {last_err}")
            except (httpx.RequestError, httpx.TimeoutException) as e:
                last_err = f"请求异常: {e}"
                logger.warning(f"LLM 网络异常（attempt {attempt+1}）: {e}")
            if attempt < self.max_retries:
                time.sleep(0.5 * (2 ** attempt))
        # 失败时写审计
        total_latency = int((time.perf_counter() - t_start) * 1000)
        if audit_metadata:
            self._log_ai_generation(
                audit_metadata=audit_metadata,
                model=self.model,
                prompt_hash=key if "key" in dir() else None,
                latency_ms=total_latency,
                status="ERROR",
                error_message=last_err,
            )
        return LLMResponse(error=last_err or "LLM 调用失败")

    def complete(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """简化接口：单轮 prompt"""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages, **kwargs)

    def embed(self, text: str) -> list[float]:
        """文本向量化（用于知识检索）

        优先使用 text2vec 本地模型；不可用时降级为简单哈希向量。
        """
        try:
            from text2vec import SentenceModel  # type: ignore
            if not hasattr(self, "_embed_model"):
                self._embed_model = SentenceModel("shibing624/text2vec-base-chinese")
            vec = self._embed_model.encode([text])
            return vec[0].tolist()
        except Exception as e:
            logger.debug(f"text2vec 不可用，降级哈希向量: {e}")
            return self._hash_vector(text, dim=768)

    # -------- 内部方法 --------

    def _call_http(
        self,
        messages: list[dict[str, str]],
        temperature: Optional[float],
        max_tokens: Optional[int],
    ) -> LLMResponse:
        """OpenAI 兼容 HTTP 调用"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        with httpx.Client(timeout=self.timeout) as client:
            r = client.post(self.api_url, headers=headers, json=body)
            r.raise_for_status()
            data = r.json()
        # 标准 OpenAI 响应
        text = ""
        if data.get("choices"):
            text = data["choices"][0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        return LLMResponse(
            text=text,
            raw=data,
            model=data.get("model", self.model),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
        )

    @staticmethod
    def _cache_key(messages: list[dict[str, str]], temperature: Optional[float], max_tokens: Optional[int]) -> str:
        raw = json.dumps({"m": messages, "t": temperature, "k": max_tokens}, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_vector(text: str, dim: int = 768) -> list[float]:
        """简单哈希向量（降级用，与 vec0 dim 对齐）"""
        h = hashlib.sha512(text.encode("utf-8")).digest()
        vec = [(b - 128) / 128.0 for b in h]
        while len(vec) < dim:
            h = hashlib.sha512(h).digest()
            vec.extend((b - 128) / 128.0 for b in h)
        return vec[:dim]

    @staticmethod
    def _estimate_tokens(messages: list[dict[str, str]]) -> int:
        """粗估消息的 token 数（按字符数 / 2.5 估算，含中英文混合）"""
        total_chars = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total_chars += len(content)
        return max(1, int(total_chars / 2.5))

    def _log_ai_generation(
        self,
        *,
        audit_metadata: dict[str, Any],
        model: str = "",
        prompt_hash: Optional[str] = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        latency_ms: int = 0,
        status: str = "OK",
        error_message: Optional[str] = None,
        cache_hit: int = 0,
    ) -> None:
        """落库 audit_ai_generation（异常隔离，不影响主流程）"""
        try:
            from services.audit_service import log_ai_generation
            log_ai_generation(
                trace_id=audit_metadata.get("trace_id"),
                agent_id=audit_metadata.get("agent_id"),
                agent_class=audit_metadata.get("agent_class"),
                skill_id=audit_metadata.get("skill_id"),
                skill_intent=audit_metadata.get("skill_intent"),
                model=model,
                prompt_hash=prompt_hash,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                latency_ms=latency_ms,
                status=status,
                error_message=error_message,
                cache_hit=cache_hit,
                request_metadata=audit_metadata,
            )
        except Exception as e:
            # 审计失败绝不阻塞主流程
            logger.debug(f"audit_ai_generation 落库异常（不影响主流程）: {e}")


# ============================================================
# 单例
# ============================================================

_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """获取 LLM 客户端单例"""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client


def reset_llm_client() -> None:
    """重置单例（测试用）"""
    global _llm_client
    _llm_client = None


# ============================================================
# 顶层便捷函数
# ============================================================

def llm_chat(
    messages: list[dict[str, str]],
    *,
    agent_id: Optional[str] = None,
    agent_class: Optional[str] = None,
    skill_id: Optional[str] = None,
    skill_intent: Optional[str] = None,
    trace_id: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    use_cache: bool = True,
    cache_key: Optional[str] = None,
) -> LLMResponse:
    """LLM 对话便捷函数（同步版，会被 Skill / Agent 直接调用）

    自动注入 audit_metadata 落库 audit_ai_generation。

    Args:
        messages: 消息列表 [{"role": "system/user", "content": "..."}]
        agent_id: 调用方 Agent 名
        agent_class: Agent 类名
        skill_id: 调用方 Skill 名
        skill_intent: Skill 的 intent
        trace_id: 追踪 ID
        temperature: 温度（None 时用 config 默认）
        max_tokens: 最大 token 数（None 时用 config 默认）
        use_cache: 是否使用缓存
        cache_key: 自定义缓存 key

    Returns:
        LLMResponse
    """
    client = get_llm_client()
    # 构造 audit_metadata（传给 client.chat）
    audit_metadata: dict[str, Any] = {}
    if agent_id:
        audit_metadata["agent_id"] = agent_id
    if agent_class:
        audit_metadata["agent_class"] = agent_class
    if skill_id:
        audit_metadata["skill_id"] = skill_id
    if skill_intent:
        audit_metadata["skill_intent"] = skill_intent
    if trace_id:
        audit_metadata["trace_id"] = trace_id
    # 其余参数也作为 metadata（便于复盘）
    if temperature is not None:
        audit_metadata["temperature"] = temperature
    if max_tokens is not None:
        audit_metadata["max_tokens"] = max_tokens

    return client.chat(
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        use_cache=use_cache,
        cache_key=cache_key,
        audit_metadata=audit_metadata or None,
    )


async def llm_chat_async(
    messages: list[dict[str, str]],
    *,
    agent_id: Optional[str] = None,
    skill_id: Optional[str] = None,
    skill_intent: Optional[str] = None,
    trace_id: Optional[str] = None,
    **kwargs: Any,
) -> LLMResponse:
    """异步版 llm_chat（在线程池中执行同步 LLMClient）"""
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        lambda: llm_chat(
            messages,
            agent_id=agent_id,
            skill_id=skill_id,
            skill_intent=skill_intent,
            trace_id=trace_id,
            **kwargs,
        ),
    )
