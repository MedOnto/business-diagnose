"""留存诊断运行输入、重试关联和提交键。"""

from alembic import op
from sqlalchemy import inspect

revision = "0004_diagnostic_run_inputs"
down_revision = "0003_drop_feature_tables"
branch_labels = None
depends_on = None

_COLUMNS = {
    "diagnostic_run": {
        "requested_by": "VARCHAR(64)",
        "idempotency_key": "VARBINARY(256)",
        "original_run_id": "VARCHAR(64)",
        "org_snapshot_id": "VARCHAR(64)",
        "result_reason": "VARCHAR(255)",
    },
    "diagnostic_case": {"input_snapshot_ids": "MEDIUMTEXT"},
    "rule_execution": {"frozen_context": "MEDIUMTEXT", "frozen_dsl": "MEDIUMTEXT"},
}


def upgrade() -> None:
    db = inspect(op.get_bind())
    for table, columns in _COLUMNS.items():
        existing = {column["name"] for column in db.get_columns(table)}
        for name, ddl in columns.items():
            if name not in existing:
                op.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl} NULL")
    indexes = {index["name"] for index in db.get_indexes("diagnostic_run")}
    if "uk_run_request" not in indexes:
        op.create_index("uk_run_request", "diagnostic_run", ["requested_by", "idempotency_key"], unique=True)


def downgrade() -> None:
    op.drop_index("uk_run_request", table_name="diagnostic_run")
    for table, columns in _COLUMNS.items():
        for name in columns:
            op.drop_column(table, name)
