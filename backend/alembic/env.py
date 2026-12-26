"""Alembic 环境配置（online 模式，MySQL）

业务现状：schema 以 raw SQL DDL 字符串描述（models/entities.py，DIALECT="mysql_native"），
未使用 SQLAlchemy ORM 声明模型。因此 Alembic 仅作为迁移"执行器"，
迁移文件用手写 SQL（op.execute / bind.execute）实现，不启用 autogenerate。
"""
from __future__ import annotations

import logging

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from utils.config import settings

log = logging.getLogger("alembic.env")


def _build_url() -> str:
    """由 settings 构建 mysql+pymysql 连接串（与 models/database.py 保持一致）"""
    return (
        f"mysql+pymysql://{settings.DB_USER}:{settings.DB_PASSWORD}"
        f"@{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}"
        f"?charset=utf8mb4"
    )


def run_migrations_online() -> None:
    # 用真实配置覆盖 ini 中的占位 url
    connectable = engine_from_config(
        {"sqlalchemy.url": _build_url()},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=None,        # 无 ORM，autogenerate 不适用
            compare_type=False,
            compare_server_default=False,
            transactional_ddl=False,     # MySQL DDL 隐式提交，逐条执行
        )
        context.run_migrations()


run_migrations_online()
