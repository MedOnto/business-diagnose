"""模型网关 stub

对应架构师方案 v1.0_20260717 第 11.1 节企业源系统集成（7）模型网关：
- 提供：LLM / Embedding / 安全（双向）
- 函数：call_llm / embed / safety_check
- 字段：固定模板响应 + 768 维零向量

Mock 实现：
- LLM 调用返回固定模板响应（不真正调用模型），保证诊断运行可在
  无 LLM 配置环境下走规则降级路径
- Embedding 返回 768 维零向量（与 utils/llm_client.py 中 vec0 dim 对齐）
- safety_check 返回固定"通过"响应，敏感词命中时返回 block

架构师方案 13.2 Agent/模型运营指标要求 LLM 不可用时降级为
"规则结果 + 固定模板报告"，本 stub 模拟的就是降级路径。
不调用真实系统，纯内存 Mock，幂等。
"""
from __future__ import annotations

import hashlib
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from loguru import logger


# ============================================================
# 默认配置
# ============================================================

# Embedding 维度（与 utils/llm_client.py 中 vec0 dim 对齐）
EMBED_DIM: int = 768

# 默认模型名
_DEFAULT_MODEL: str = "mock-llm-stub"

# 简单敏感词字典（用于 safety_check）
_SENSITIVE_WORDS: list[str] = [
    "辞退",
    "开除",
    "扣绩效",
    "降薪",
    "PIP",
]


# ============================================================
# 工具函数
# ============================================================

def _now_iso() -> str:
    return datetime.now().isoformat()


def _request_id() -> str:
    return f"REQ_{uuid.uuid4().hex[:12]}"


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ============================================================
# 主函数
# ============================================================

def call_llm(
    messages: list[dict[str, str]],
    *,
    model: Optional[str] = None,
    temperature: float = 0.3,
    max_tokens: int = 1024,
    **kwargs: Any,
) -> dict:
    """调用 LLM（Mock 模板响应）

    Args:
        messages: OpenAI 风格的 messages 列表
        model: 模型名（可选）
        temperature: 采样温度（Mock 忽略）
        max_tokens: 最大 tokens（Mock 忽略）

    Returns:
        dict，含 ok / request_id / model / choices / usage / latency_ms
    """
    req_id = _request_id()
    user_text = ""
    for m in messages:
        if m.get("role") == "user":
            user_text = m.get("content", "")
            break
    logger.info(
        f"llm_gateway_stub.call_llm(req_id={req_id}, msgs={len(messages)}, "
        f"user_len={len(user_text)})"
    )
    t0 = time.perf_counter()
    # 固定模板响应
    text = (
        "[Mock LLM 响应] 已收到您的请求。"
        "在无 LLM 配置环境下，本响应为模板降级输出，"
        "诊断结果应以规则引擎输出为准。"
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "ok": True,
        "request_id": req_id,
        "model": model or _DEFAULT_MODEL,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": max(1, len(user_text) // 2),
            "completion_tokens": max(1, len(text) // 2),
            "total_tokens": max(2, (len(user_text) + len(text)) // 2),
        },
        "latency_ms": latency_ms,
        "cached": False,
    }


def embed(text: str) -> list[float]:
    """文本向量化（返回 768 维零向量）

    与 utils/llm_client.py 中 text2vec 降级路径对齐：当真实模型不可用时，
    返回零向量；上层使用 vec0 索引时可直接与零向量比较。

    Args:
        text: 待向量化的文本

    Returns:
        list[float]，长度恒为 EMBED_DIM（768）
    """
    logger.debug(
        f"llm_gateway_stub.embed(text_len={len(text)}, dim={EMBED_DIM})"
    )
    # 幂等：基于 text 哈希生成稳定的小幅扰动（保持接近零向量）
    h = hashlib.sha512(text.encode("utf-8")).digest()
    vec = [0.0] * EMBED_DIM
    # 仅在少量维度上引入稳定扰动，便于测试观察
    for i in range(0, min(len(h), EMBED_DIM)):
        vec[i] = (h[i] - 128) / 128_000.0  # 极小扰动
    return vec


def safety_check(text: str) -> dict:
    """文本安全检查

    检查文本是否包含敏感词（辞退/开除/扣绩效/降薪/PIP 等，
    架构师方案 10.3 合规边界：AI 不得自动 PIP/淘汰/扣绩效）。

    Args:
        text: 待检查文本

    Returns:
        dict，含 ok / passed / blocked_words / request_id / checked_at
    """
    req_id = _request_id()
    logger.info(f"llm_gateway_stub.safety_check(req_id={req_id}, text_len={len(text)})")
    blocked: list[str] = []
    lower_text = text.lower()
    for word in _SENSITIVE_WORDS:
        if word.lower() in lower_text:
            blocked.append(word)
    passed = len(blocked) == 0
    return {
        "ok": True,
        "passed": passed,
        "blocked_words": blocked,
        "request_id": req_id,
        "text_hash": _hash_text(text),
        "checked_at": _now_iso(),
        "policy": "AI_MUST_NOT_AUTO_PIP_OR_PENALTY",
    }


__all__ = ["call_llm", "embed", "safety_check", "EMBED_DIM"]
