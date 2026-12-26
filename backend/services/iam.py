"""IAM - RBAC + ABAC 权限决策

架构师方案 10.1 权限模型：
- SSO + RBAC + ABAC + 行列权限
- 个人卡：本人 + 管理链；同级/下级不可见
- 排名与明细最小披露
- 知识检索先过滤权限再召回
- 离职数据只读归档；导出审批 + 水印
"""
from __future__ import annotations

from typing import Any, Optional

from loguru import logger

from models.database import db_conn
from utils.jwt_auth import UserContext, require_permission


# ============================================================
# 角色定义
# ============================================================

class Role:
    ADMIN = "admin"               # 系统管理员
    MGMT = "management"           # 经营管理部
    REGION_MGR = "region_manager"  # 区域经理
    DISTRICT_MGR = "district_manager"  # 地区经理
    REP = "representative"        # 代表
    ANALYST = "analyst"           # 业务分析
    COMPLIANCE = "compliance"     # 合规
    AUDITOR = "auditor"           # 审计
    DATA_OWNER = "data_owner"     # 数据 Owner


# ============================================================
# 权限定义
# ============================================================

class Permission:
    # 项目
    PROJECT_CREATE = "project:create"
    PROJECT_READ = "project:read"
    PROJECT_PUBLISH = "project:publish"
    # 规则
    RULE_CREATE = "rule:create"
    RULE_READ = "rule:read"
    RULE_SIMULATE = "rule:simulate"
    RULE_PUBLISH = "rule:publish"
    # 策略（P0-1 多项目支撑 2026-07-25）
    STRATEGY_CREATE = "strategy:create"
    STRATEGY_READ = "strategy:read"
    STRATEGY_PUBLISH = "strategy:publish"
    STRATEGY_DELETE = "strategy:delete"
    # 审批流模板（P0-3 多项目支撑 2026-07-25）
    WORKFLOW_TEMPLATE_CREATE = "workflow_template:create"
    WORKFLOW_TEMPLATE_READ = "workflow_template:read"
    WORKFLOW_TEMPLATE_PUBLISH = "workflow_template:publish"
    WORKFLOW_TEMPLATE_DELETE = "workflow_template:delete"
    # 运行
    RUN_START = "run:start"
    RUN_READ = "run:read"
    RUN_RETRY = "run:retry"
    # 案例
    CASE_READ_OWN = "case:read_own"          # 本人 + 管理链
    CASE_READ_ALL = "case:read_all"          # 全量
    CASE_PUBLISH = "case:publish"
    CASE_APPEAL = "case:appeal"
    CASE_DECIDE_APPEAL = "case:decide_appeal"
    CASE_REVIEW = "case:review"
    CASE_MANUAL_LABEL = "case:manual_label"  # M4 双轨人工对照标注
    # 计划
    PLAN_CREATE = "plan:create"
    PLAN_APPROVE = "plan:approve"
    PLAN_REJECT = "plan:reject"
    PLAN_CHECKPOINT = "plan:checkpoint"
    # 工作流
    WORKFLOW_ESCALATE = "workflow:escalate"
    # 知识
    KNOWLEDGE_CANDIDATE = "knowledge:candidate"
    # 审计
    AUDIT_READ = "audit:read"
    AUDIT_EXPORT = "audit:export"
    # 系统
    USER_MANAGE = "user:manage"
    # M5 验收报告
    REPORT_READ = "report:read"          # 查看 Q3 验收报告
    REPORT_DECIDE = "report:decide"      # 提交 Go/No-Go 决议
    GOVERNANCE_READ = "governance:read"  # 治理中心（验收页 + 审计）入口
    # M6 三层融合验收
    # M7 正式 PDCA 闭环运行
    # M8 三模块整合与 v5.0
    # M9 v4.0 全面应用评估
    M9_RULE_EVAL_READ = "m9:rule_eval:read"        # 规则评估 + 进化建议
    M9_ROOTCAUSE_READ = "m9:rootcause:read"        # 跨域根因 Agent v4.0
    M9_TEMPLATE_READ = "m9:template:read"          # 项目模板中心 + 可配置新增
    M9_GOVERNANCE_READ = "m9:governance:read"      # 推广治理审计 + 准确率证据
    # M10 跨业务中心复用（2028-06-30，集团内 BU = 业务中心）
    M10_ABSTRACTION_READ = "m10:abstraction:read"  # 业务抽象层（公共 vs 特有）
    M10_TENANT_READ = "m10:tenant:read"            # 多业务中心隔离证据
    M10_INDUSTRY_READ = "m10:industry:read"        # 行业模板中心
    M10_READINESS_READ = "m10:readiness:read"      # 准入评估 + 知识隔离 + 模板市场


# 角色 → 默认权限映射
ROLE_PERMISSIONS: dict[str, list[str]] = {
    Role.ADMIN: ["*"],
    Role.MGMT: [
        Permission.PROJECT_CREATE, Permission.PROJECT_READ, Permission.PROJECT_PUBLISH,
        Permission.RULE_CREATE, Permission.RULE_SIMULATE, Permission.RULE_PUBLISH,
        Permission.STRATEGY_CREATE, Permission.STRATEGY_READ, Permission.STRATEGY_PUBLISH, Permission.STRATEGY_DELETE,
        Permission.WORKFLOW_TEMPLATE_CREATE, Permission.WORKFLOW_TEMPLATE_READ,
        Permission.WORKFLOW_TEMPLATE_PUBLISH, Permission.WORKFLOW_TEMPLATE_DELETE,
        Permission.RUN_START, Permission.RUN_READ, Permission.RUN_RETRY,
        Permission.CASE_READ_ALL, Permission.CASE_PUBLISH, Permission.CASE_DECIDE_APPEAL, Permission.CASE_REVIEW,
        Permission.CASE_MANUAL_LABEL,
        Permission.PLAN_APPROVE, Permission.PLAN_REJECT,
        Permission.WORKFLOW_ESCALATE,
        Permission.AUDIT_READ, Permission.AUDIT_EXPORT,
        Permission.REPORT_READ, Permission.REPORT_DECIDE,
        Permission.GOVERNANCE_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.REGION_MGR: [
        Permission.PROJECT_READ, Permission.RUN_READ,
        Permission.CASE_READ_ALL, Permission.CASE_PUBLISH, Permission.CASE_DECIDE_APPEAL, Permission.CASE_REVIEW,
        Permission.CASE_MANUAL_LABEL,
        Permission.PLAN_APPROVE, Permission.PLAN_REJECT,
        Permission.WORKFLOW_ESCALATE,
        Permission.REPORT_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.DISTRICT_MGR: [
        Permission.PROJECT_READ, Permission.RUN_READ,
        Permission.CASE_READ_ALL, Permission.CASE_PUBLISH, Permission.CASE_DECIDE_APPEAL, Permission.CASE_REVIEW,
        Permission.CASE_MANUAL_LABEL,
        Permission.PLAN_APPROVE, Permission.PLAN_REJECT,
        Permission.REPORT_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.REP: [
        Permission.CASE_READ_OWN, Permission.CASE_APPEAL,
        Permission.PLAN_CREATE, Permission.PLAN_CHECKPOINT,
        Permission.REPORT_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.ANALYST: [
        Permission.PROJECT_READ, Permission.RUN_READ, Permission.RULE_SIMULATE,
        Permission.CASE_READ_ALL,
        Permission.CASE_MANUAL_LABEL,
        Permission.REPORT_READ, Permission.GOVERNANCE_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.COMPLIANCE: [
        Permission.CASE_READ_ALL, Permission.AUDIT_READ,
        Permission.CASE_MANUAL_LABEL,
        Permission.REPORT_READ, Permission.REPORT_DECIDE, Permission.GOVERNANCE_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.AUDITOR: [
        Permission.AUDIT_READ, Permission.AUDIT_EXPORT,
        Permission.PROJECT_READ, Permission.RULE_READ,
        Permission.REPORT_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
    Role.DATA_OWNER: [
        Permission.PROJECT_READ, Permission.RUN_READ,
        Permission.REPORT_READ, Permission.GOVERNANCE_READ,
        Permission.M9_RULE_EVAL_READ, Permission.M9_ROOTCAUSE_READ, Permission.M9_TEMPLATE_READ, Permission.M9_GOVERNANCE_READ,
        Permission.M10_ABSTRACTION_READ, Permission.M10_TENANT_READ, Permission.M10_INDUSTRY_READ, Permission.M10_READINESS_READ,
    ],
}


def get_user_permissions(user: UserContext) -> list[str]:
    """获取用户所有权限（角色聚合）"""
    if "admin" in user.roles or "*" in user.permissions:
        return ["*"]
    perms: set[str] = set(user.permissions)
    for role in user.roles:
        perms.update(ROLE_PERMISSIONS.get(role, []))
    return sorted(perms)


def has_permission(user: UserContext, perm: str) -> bool:
    """权限判定"""
    perms = get_user_permissions(user)
    if "*" in perms:
        return True
    return perm in perms


# ============================================================
# ABAC：个人卡可见性
# ============================================================

def can_view_case(
    user: UserContext,
    *,
    case_subject_id: Optional[str] = None,
    case_org_id: Optional[str] = None,
    case_org_level: Optional[str] = None,
) -> tuple[bool, str]:
    """判定用户是否可查看某诊断卡

    返回 (可见, 原因)：
    - 本人：可见
    - 管理链：可见（地区经理看下属代表；区域经理看下属地区+代表；...）
    - 同级/下级：不可见
    - 全量读权限：可见
    """
    # 1. 全量读权限
    if has_permission(user, Permission.CASE_READ_ALL):
        return True, "CASE_READ_ALL"

    # 2. 本人
    if user.person_id and case_subject_id and user.person_id == case_subject_id:
        return True, "SELF"

    # 3. 仅本人读权限但非本人
    if not has_permission(user, Permission.CASE_READ_OWN):
        return False, "无权限"

    # 4. 管理链：通过组织层级判定
    #    简化：根据 user.org_level 判定
    #    REPRESENTATIVE → 同级，不可见
    #    DISTRICT_MANAGER → 看下属代表（需 case_org_level == REP 且 case_org_id 在管辖范围内）
    #    REGION_MANAGER → 看下属地区与代表
    user_level = user.org_level or _infer_level_from_roles(user.roles)
    case_level = case_org_level

    if not user_level or not case_level:
        return False, "组织层级信息不足"

    level_order = ["REP", "DISTRICT", "REGION", "AREA", "NATIONAL"]
    try:
        u_idx = level_order.index(user_level)
        c_idx = level_order.index(case_level)
    except ValueError:
        return False, "组织层级无效"

    # 用户层级必须高于案例层级（管理链向上）
    if u_idx > c_idx:
        # TODO: 严格判定是否在直接管理链（通过 position_assignment）
        # MVP 简化：层级更高即可见
        return True, f"MANAGEMENT_CHAIN({user_level}>{case_level})"

    # 同级/下级：不可见
    return False, f"同级或下级不可见（{user_level}<={case_level}）"


def _infer_level_from_roles(roles: list[str]) -> Optional[str]:
    """从角色推断组织层级"""
    if Role.REGION_MGR in roles:
        return "REGION"
    if Role.DISTRICT_MGR in roles:
        return "DISTRICT"
    if Role.REP in roles:
        return "REP"
    if Role.MGMT in roles or Role.ADMIN in roles:
        return "NATIONAL"
    return None



def _can_access_org(user: UserContext, org_id: Optional[str]) -> bool:
    """是否可访问指定组织（本组织或下属）"""
    if not org_id:
        return True
    if has_permission(user, Permission.CASE_READ_ALL):
        return True
    if user.org_id == org_id:
        return True
    # TODO: 通过 organization 树判定 ancestor/descendant
    # MVP 简化：层级高即可见
    user_level = user.org_level or _infer_level_from_roles(user.roles)
    return user_level in ("REGION", "AREA", "NATIONAL")


# ============================================================
# 列权限（脱敏）
# ============================================================

SENSITIVE_FIELDS = {
    "name", "employee_id", "phone", "email", "id_card",
    "bank_account", "salary", "person_id",
}


def mask_sensitive_fields(
    user: UserContext,
    data: dict[str, Any],
    *,
    allow_self: bool = True,
    self_id: Optional[str] = None,
) -> dict[str, Any]:
    """列权限脱敏

    - 非全量读权限且非本人数据：脱敏敏感字段
    """
    if has_permission(user, Permission.CASE_READ_ALL):
        return data
    if allow_self and self_id and user.person_id == self_id:
        return data

    masked = dict(data)
    for f in SENSITIVE_FIELDS:
        if f in masked and masked[f]:
            v = str(masked[f])
            if len(v) > 4:
                masked[f] = v[:2] + "***" + v[-2:]
            else:
                masked[f] = "***"
    return masked


# ============================================================
# 权限策略持久化（access_policy 表）
# ============================================================

def get_access_policy(resource_type: str, resource_id: str) -> Optional[dict[str, Any]]:
    """获取资源的访问策略"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM access_policy WHERE resource_type = ? AND resource_id = ?",
            (resource_type, resource_id),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def list_user_policies(user_id: str) -> list[dict[str, Any]]:
    """列出用户相关的所有访问策略"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT * FROM access_policy WHERE principal_id = ?",
            (user_id,),
        )
        return [dict(r) for r in cur.fetchall()]
