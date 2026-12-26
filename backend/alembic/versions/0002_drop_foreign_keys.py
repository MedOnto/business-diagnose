"""删除全部外键约束（db 层不保留外键）

项目约定（2026-07-25）：数据库层不依赖外键约束，引用完整性由应用层保证。
本迁移动态读取 information_schema 中的全部外键并删除，幂等（已无外键则为 no-op）。

downgrade()：按约定为有意删除，不重建外键；如需恢复，请从备份或历史 DDL 重建。
"""
from __future__ import annotations

import logging

from alembic import op
from sqlalchemy import text

log = logging.getLogger("alembic.migration.0002")

revision = "0002_drop_foreign_keys"
down_revision = "0001_normalize_ids"
branch_labels = None
depends_on = None


def _existing_fks(bind) -> list[dict]:
    rows = bind.execute(text(
        """
        SELECT k.TABLE_NAME AS table_name, k.COLUMN_NAME AS column_name,
               k.REFERENCED_TABLE_NAME AS ref_table,
               k.REFERENCED_COLUMN_NAME AS ref_column,
               k.CONSTRAINT_NAME AS constraint_name
        FROM information_schema.KEY_COLUMN_USAGE k
        WHERE k.TABLE_SCHEMA = DATABASE()
          AND k.REFERENCED_TABLE_NAME IS NOT NULL
        ORDER BY k.TABLE_NAME, k.CONSTRAINT_NAME
        """
    )).fetchall()
    return [dict(r._mapping) for r in rows]


def upgrade() -> None:
    bind = op.get_bind()
    fks = _existing_fks(bind)
    for fk in fks:
        bind.execute(text(
            f"ALTER TABLE `{fk['table_name']}` DROP FOREIGN KEY `{fk['constraint_name']}`"
        ))
    log.info("已删除 %s 个外键约束（db 层不保留外键）", len(fks))


def downgrade() -> None:
    # 按项目约定，外键删除为有意操作，不重建。
    log.info("downgrade 为 no-op：外键删除为有意操作（db 层不保留外键）")
