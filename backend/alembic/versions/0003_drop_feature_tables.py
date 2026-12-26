"""删除已下线的功能表（知识沉淀 / 各里程碑验收报告 / 导出审批 / 阀门配置）

2026-07-25 业务决策：以下 12 项功能要么没有必要、要么上线半年后再考虑，
已从后端代码与 entities.py DDL 中整体删除。本迁移将库中对应的 16 张表一并 DROP。

幂等：使用 DROP TABLE IF EXISTS，重复执行为 no-op。
由于 prior 迁移 0002 已删除全部外键，本迁移无需处理外键约束。

downgrade()：表删除为有意的不可逆操作，不重建（DDL 已从 entities.py 移除）。
"""
from __future__ import annotations

import logging

from alembic import op
from sqlalchemy import text

log = logging.getLogger("alembic.migration.0003")

revision = "0003_drop_feature_tables"
down_revision = "0002_drop_foreign_keys"
branch_labels = None
depends_on = None

# 已下线的功能表（与 entities.py 删除清单一致）
REMOVED_TABLES = [
    "knowledge_item",
    "knowledge_reuse",
    "integration_link",
    "q3_kpi",
    "pilot_issue",
    "go_no_go_decision",
    "pilot_monthly_report",
    "rule_replay",
    "q4_coverage_report",
    "q4_approval_flow_sla",
    "pdca_cycle",
    "trend_escalation",
    "accuracy_v3",
    "rule_retire_log",
    "export_request",
    "valve_config",
]


def upgrade() -> None:
    bind = op.get_bind()
    dropped = []
    for tbl in REMOVED_TABLES:
        exists = bind.execute(text(
            "SELECT 1 FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
        ), {"t": tbl}).fetchone()
        if exists:
            bind.execute(text(f"DROP TABLE IF EXISTS `{tbl}`"))
            dropped.append(tbl)
    log.info("已删除 %s 张下线功能表：%s", len(dropped), dropped)


def downgrade() -> None:
    # 表删除为有意的不可逆操作；如需恢复，请从历史 DDL / 备份重建。
    log.info("downgrade 为 no-op：下线功能表删除为有意操作（DDL 已从 entities.py 移除）")
