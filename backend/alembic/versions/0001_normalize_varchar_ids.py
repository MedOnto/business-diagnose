"""归一化 id 类列 VARCHAR(255) -> VARCHAR(64

解决 legacy 库（旧 _adapt_schema 把 TEXT 主键/外键列统一转成 VARCHAR(255)）
与新原生 DDL（VARCHAR(64)）之间的类型不一致、
init_db() 不再需要"去 FK 兼容"降级分支即可正常建表。

安全设计：
- 升级前对每一个 id 列做 MAX(CHAR_LENGTH) 校验，存在 > 64 的值则整体中止，绝不截断数据。
- 修改列类型前先删除全部外键（避免 3780 冲突）；按项目约定 db 层不保留外键，故改完不再重建，引用完整性由应用层保证。
- downgrade() 可逆：VARCHAR(64) -> VARCHAR(255)，同样带回溯保护。

Revision ID: 0001_normalize_ids
Revises:
Create Date: 2026-07-25
"""
from __future__ import annotations

import logging

from alembic import op
from sqlalchemy import text

log = logging.getLogger("alembic.migration.0001")

revision = "0001_normalize_ids"
down_revision = None
branch_labels = None
depends_on = None

TARGET_LEN = 64
LEGACY_LEN = 255


def _esc(s) -> str:
    return str(s).replace("'", "''")


def _id_columns(bind, length: int) -> list[dict]:
    """返回当前库中需要归一化的 id 类列（VARCHAR(<length>)，列名 'id' 或 '*_id'）"""
    rows = bind.execute(text(
        """
        SELECT TABLE_NAME, COLUMN_NAME, IS_NULLABLE, COLUMN_DEFAULT,
               COLUMN_COMMENT, CHARACTER_SET_NAME, COLLATION_NAME, EXTRA
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND DATA_TYPE = 'varchar'
          AND CHARACTER_MAXIMUM_LENGTH = :length
          AND (COLUMN_NAME = 'id' OR COLUMN_NAME LIKE '%\\_id')
        ORDER BY TABLE_NAME, COLUMN_NAME
        """
    ), {"length": length}).fetchall()
    return [dict(r._mapping) for r in rows]


def _max_len(bind, table: str, col: str) -> int:
    res = bind.execute(text(f"SELECT MAX(CHAR_LENGTH(`{col}`)) AS m FROM `{table}`")).fetchone()
    return int((res._mapping["m"] or 0) if res else 0)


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


def _fk_exists(bind, table: str, name: str) -> bool:
    res = bind.execute(text(
        "SELECT 1 FROM information_schema.REFERENTIAL_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND CONSTRAINT_NAME = :n"
    ), {"n": name}).fetchone()
    return res is not None


def _build_modify(col: dict, length: int) -> str:
    """保留原有 NULL/DEFAULT/COMMENT/字符集，仅改长度为 <length>"""
    parts = [f"`{col['COLUMN_NAME']}` VARCHAR({length})"]
    if col.get("CHARACTER_SET_NAME"):
        parts.append(f"CHARACTER SET {col['CHARACTER_SET_NAME']}")
    if col.get("COLLATION_NAME"):
        parts.append(f"COLLATE {col['COLLATION_NAME']}")
    parts.append("NULL" if col["IS_NULLABLE"] == "YES" else "NOT NULL")
    default = col.get("COLUMN_DEFAULT")
    if default is not None:
        parts.append(f"DEFAULT '{_esc(default)}'")
    if col.get("EXTRA"):
        parts.append(col["EXTRA"])
    if col.get("COLUMN_COMMENT"):
        parts.append(f"COMMENT '{_esc(col['COLUMN_COMMENT'])}'")
    return f"ALTER TABLE `{col['TABLE_NAME']}` MODIFY COLUMN " + " ".join(parts)


def _normalize(bind, from_len: int, to_len: int) -> None:
    cols = _id_columns(bind, from_len)
    if not cols:
        log.info("无可归一化的 VARCHAR(%s) id 列，跳过", from_len)
        return
    # 1) 安全校验：任何 id 值超过目标长度则中止（绝不静默截断）
    for c in cols:
        mx = _max_len(bind, c["TABLE_NAME"], c["COLUMN_NAME"])
        if mx > to_len:
            raise RuntimeError(
                f"归一化中止：{c['TABLE_NAME']}.{c['COLUMN_NAME']} "
                f"存在长度 {mx} > {to_len} 的值，请先清洗数据"
            )
    # 2) 暂存并删除全部外键（避免修改被引用列类型时 3780 冲突）
    fks = _existing_fks(bind)
    for fk in fks:
        bind.execute(text(
            f"ALTER TABLE `{fk['table_name']}` DROP FOREIGN KEY `{fk['constraint_name']}`"
        ))
    # 3) 修改列类型（保留其余属性）
    for c in cols:
        bind.execute(text(_build_modify(c, to_len)))
    log.info("归一化完成：%s 个 id 列 -> VARCHAR(%s)（db 层不保留外键，故不重建）",
             len(cols), to_len)


def upgrade() -> None:
    _normalize(op.get_bind(), LEGACY_LEN, TARGET_LEN)


def downgrade() -> None:
    _normalize(op.get_bind(), TARGET_LEN, LEGACY_LEN)
