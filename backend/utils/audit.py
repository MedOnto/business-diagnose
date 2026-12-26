"""HMAC 审计签名工具

架构师方案 10.3 合规边界 + 13.1 可追溯：
- 100% 正式诊断可定位到数据、指标、规则、组织、模型和人工操作版本
- 审计事件 HMAC 签名防篡改
- before/after hash 支持变更比对
"""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Optional

from utils.config import settings


def _hmac_key() -> bytes:
    return settings.AUDIT_HMAC_KEY.encode("utf-8")


def compute_hash(payload: Any) -> str:
    """对任意可序列化对象计算 SHA-256 哈希（稳定排序）"""
    try:
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        text = str(payload)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sign_payload(payload: Any) -> str:
    """对 payload 计算 HMAC-SHA256 签名"""
    try:
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        text = str(payload)
    return hmac.new(_hmac_key(), text.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signature(payload: Any, signature: str) -> bool:
    """验证 HMAC 签名（恒定时间比较防时序攻击）"""
    expected = sign_payload(payload)
    return hmac.compare_digest(expected, signature or "")


def diff_hashes(before: Optional[str], after: Optional[str]) -> dict[str, Any]:
    """变更比对：返回 before/after/changed"""
    return {
        "before": before,
        "after": after,
        "changed": before != after,
    }


def redact_pii(text: str, fields: Optional[set[str]] = None) -> str:
    """简单 PII 脱敏（身份证/手机号/邮箱）"""
    import re
    if not text:
        return text
    # 手机号 11 位
    text = re.sub(r"1[3-9]\d{9}", "***手机号***", text)
    # 身份证 18 位
    text = re.sub(r"\d{17}[\dXx]", "***身份证***", text)
    # 邮箱
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "***邮箱***", text)
    # 指定字段
    if fields:
        for f in fields:
            text = re.sub(rf"{f}['\"]?\s*[:=]\s*['\"]?[^'\"\s,]+", f"{f}=***", text, flags=re.IGNORECASE)
    return text
