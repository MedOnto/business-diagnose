"""数据契约 stub 注册表

按架构师方案 v1.0_20260717 第 11.1 节，列出 7 个企业源系统集成：
- 数智云平台（流向 / 收入 M2 / 开发数据）
- 帆软/镜像数仓（C2/C3 财务数据）
- 报销/财务支付系统（招待费明细，附件5 v4.20 核心）
- CRM/SFE/AI查房（客户 / 会议 / 查房）
- HR/定岗台账（人员与分管关系）
- 工作协同/小龙虾/钉钉（待办 / 通知 / 审批）
- 模型网关（LLM / Embedding / 安全）

每个 stub 模块提供 `fetch_*` 主函数，返回 Mock 数据（不调用真实系统），
所有数据基于 period + subject_id 稳定生成，保证幂等。
"""
from __future__ import annotations

from typing import Any


# stub 注册表：源系统名 -> 模块路径
STUB_REGISTRY: dict[str, str] = {
    "cloud_platform": "data.contracts.cloud_stub",
    "finance_payment": "data.contracts.fin_stub",
    "reimbursement": "data.contracts.reimbursement_stub",
    "crm": "data.contracts.crm_stub",
    "hr": "data.contracts.hr_stub",
    "collab": "data.contracts.collab_stub",
    "llm_gateway": "data.contracts.llm_gateway_stub",
}


def list_stubs() -> list[str]:
    """列出所有已注册的 stub 名称"""
    return list(STUB_REGISTRY.keys())


def get_stub(name: str) -> Any:
    """按名称获取 stub 模块"""
    import importlib

    if name not in STUB_REGISTRY:
        raise KeyError(f"未注册的 stub: {name}; 可用: {list(STUB_REGISTRY.keys())}")
    return importlib.import_module(STUB_REGISTRY[name])


__all__ = ["STUB_REGISTRY", "list_stubs", "get_stub"]
