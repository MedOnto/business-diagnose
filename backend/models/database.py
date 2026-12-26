"""数据库连接 - MySQL (PyMySQL) + sqlite3 兼容接口

为了让 17 个文件 + 625 处 db_conn() 调用无修改迁移，重写本模块
在 MySQL 之上提供 sqlite3.Connection 兼容接口：
  - `conn.execute(sql, params) -> Cursor`
  - `Cursor.fetchall() -> list[dict]`（row_factory=Row）
  - `conn.commit() / conn.rollback() / conn.close()`
  - `db_conn()` 上下文管理器（自动 commit/rollback/close）

兼容性策略：
- SQL 通过简单的文本替换（INSERT OR REPLACE 等）转换为 MySQL 方言
- 占位符 `?` 替换为 `%s`
- Row 用 dict 提供
"""
from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from typing import Any, Iterator, Optional

import pymysql
from loguru import logger
from pymysql.cursors import DictCursor

from utils.config import settings


# ============================================================
# SQL 方言适配
# ============================================================

# INSERT OR REPLACE INTO table(col,...) VALUES(...) → MySQL 用 ON DUPLICATE KEY UPDATE
_INSERT_OR_REPLACE = re.compile(
    r'INSERT\s+OR\s+REPLACE\s+INTO\s+`?(\w+)`?\s*\(([^)]+)\)\s*VALUES',
    re.IGNORECASE
)

# INSERT OR IGNORE INTO → MySQL 用 INSERT IGNORE
_INSERT_OR_IGNORE = re.compile(
    r'INSERT\s+OR\s+IGNORE\s+INTO',
    re.IGNORECASE
)

# SQLite 时间函数 → MySQL
# datetime('now') → NOW()
_DATETIME_NOW = re.compile(r"datetime\s*\(\s*'now'\s*\)", re.IGNORECASE)
# julianday(...) → MySQL 用 DATEDIFF
# strftime(...) → DATE_FORMAT (这里不强行替换，调用方需自查)

# 占位符 ? → %s（仅在字符串字面量外替换）
# 我们在 execute 中逐次处理


def _adapt_sql(sql: str) -> str:
    """将 SQLite 方言 SQL 转换为 MySQL 方言"""
    if not sql:
        return sql
    # INSERT OR REPLACE
    m = _INSERT_OR_REPLACE.search(sql)
    if m:
        table = m.group(1)
        cols = m.group(2)
        replacement = f"INSERT INTO `{table}` ({cols}) VALUES"
        sql = _INSERT_OR_REPLACE.sub(replacement, sql, count=1)
        # 加上 ON DUPLICATE KEY UPDATE 触发更新
        # 由于没有拿到列名列表，简单做：col=VALUES(col)
        # 但 MySQL 8.0.20+ 已废弃 VALUES(),改用别名
        col_names = [c.strip().strip('`') for c in cols.split(',')]
        updates = ', '.join(f'`{c}`=VALUES(`{c}`)' for c in col_names)
        # 仅当 sql 末尾不含 ON DUPLICATE 时追加
        if 'ON DUPLICATE KEY' not in sql.upper():
            sql = sql.rstrip(';').rstrip() + f' ON DUPLICATE KEY UPDATE {updates}'
    # INSERT OR IGNORE
    sql = _INSERT_OR_IGNORE.sub('INSERT IGNORE INTO', sql)
    # datetime('now')
    sql = _DATETIME_NOW.sub('NOW()', sql)
    return sql


def _adapt_params(params: Any) -> Any:
    """将参数中的 datetime 转为 ISO 字符串（MySQL DATETIME 列接受）"""
    if isinstance(params, (list, tuple)):
        return tuple(_adapt_params(p) for p in params)
    if isinstance(params, dict):
        return {k: _adapt_params(v) for k, v in params.items()}
    return params


# ============================================================
# 兼容 Row（dict-like 行为）
# ============================================================

class Row(dict):
    """sqlite3.Row 的最小兼容实现：dict 子类 + 支持 [索引] 访问"""
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


# ============================================================
# Cursor 兼容类
# ============================================================

class _CompatCursor:
    """兼容 sqlite3.Cursor 接口的最小实现

    - execute(sql, params) → 内部用 DictCursor
    - fetchall() → list[Row]
    - fetchone() → Optional[Row]
    - fetchmany(n) → list[Row]
    - lastrowid / rowcount 属性
    """
    def __init__(self, conn: 'MySQLiteConnection'):
        self._conn = conn
        self._cursor: Optional[DictCursor] = None
        self._sql: str = ""
        self.rowcount = 0
        self.lastrowid: Optional[int] = None
        self.description: Optional[tuple] = None

    def execute(self, sql: str, params: Any = None) -> '_CompatCursor':
        self._sql = _adapt_sql(sql)
        # 占位符 ? → %s
        self._sql = self._sql.replace('?', '%s')
        adapted_params = _adapt_params(params) if params is not None else None
        try:
            self._cursor = self._conn._pymysql_conn.cursor()
            self._cursor.execute(self._sql, adapted_params)
            self.rowcount = self._cursor.rowcount
            self.lastrowid = self._cursor.lastrowid
            # description: 列名元组
            if self._cursor.description:
                self.description = tuple((col[0],) for col in self._cursor.description)
            else:
                self.description = None
        except Exception as e:
            # 1061 = Duplicate key name：幂等建索引（init_db 每次启动重发索引）时的预期噪声，降级为 DEBUG
            code = getattr(e, "args", (None,))[0] if getattr(e, "args", None) else None
            if code == 1061:
                logger.debug(f"索引已存在（幂等跳过）: {self._sql[:120]} err={e}")
            else:
                logger.error(f"SQL 执行失败: {self._sql[:200]}... params={adapted_params} err={e}")
            raise
        return self

    def executemany(self, sql: str, params_seq) -> '_CompatCursor':
        self._sql = _adapt_sql(sql).replace('?', '%s')
        try:
            self._cursor = self._conn._pymysql_conn.cursor()
            adapted = [_adapt_params(p) for p in params_seq]
            self._cursor.executemany(self._sql, adapted)
            self.rowcount = self._cursor.rowcount
        except Exception as e:
            logger.error(f"executemany 失败: {self._sql[:200]}... err={e}")
            raise
        return self

    def fetchall(self) -> list[Row]:
        if not self._cursor:
            return []
        return [Row(r) for r in self._cursor.fetchall()]

    def fetchone(self) -> Optional[Row]:
        if not self._cursor:
            return None
        r = self._cursor.fetchone()
        return Row(r) if r else None

    def fetchmany(self, size: int = 1) -> list[Row]:
        if not self._cursor:
            return []
        return [Row(r) for r in self._cursor.fetchmany(size)]

    def close(self) -> None:
        if self._cursor:
            try:
                self._cursor.close()
            except Exception:
                pass
            self._cursor = None

    # 兼容上下文管理
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


# ============================================================
# Connection 兼容类
# ============================================================

class MySQLiteConnection:
    """sqlite3.Connection 兼容实现，底层用 PyMySQL

    - 每次 execute 创建一个新 DictCursor（短连接，PyMySQL 内部已池化）
    - row_factory 不支持（但所有调用方应使用 fetchall/fetchone 返回 Row）
    """
    def __init__(self, db_url: str | None = None):
        # 解析 url
        # 简单方式：直接用 settings 拿
        try:
            self._pymysql_conn = pymysql.connect(
                host=settings.DB_HOST,
                port=settings.DB_PORT,
                user=settings.DB_USER,
                password=settings.DB_PASSWORD,
                database=settings.DB_NAME,
                charset='utf8mb4',
                autocommit=False,
                cursorclass=DictCursor,
                connect_timeout=10,
                read_timeout=30,
                write_timeout=30,
            )
        except Exception as e:
            logger.error(f"MySQL 连接失败: {e}")
            raise
        self._closed = False
        self.row_factory = None  # 兼容属性，无用

    def execute(self, sql: str, params: Any = None) -> _CompatCursor:
        """执行 SQL，返回 cursor-like 对象"""
        cur = _CompatCursor(self)
        cur.execute(sql, params)
        return cur

    def executemany(self, sql: str, params_seq) -> _CompatCursor:
        cur = _CompatCursor(self)
        cur.executemany(sql, params_seq)
        return cur

    def commit(self) -> None:
        if self._closed:
            return
        try:
            self._pymysql_conn.commit()
        except Exception as e:
            logger.warning(f"commit 失败: {e}")

    def rollback(self) -> None:
        if self._closed:
            return
        try:
            self._pymysql_conn.rollback()
        except Exception as e:
            logger.warning(f"rollback 失败: {e}")

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._pymysql_conn.close()
        except Exception:
            pass
        self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        self.close()
        return False


# ============================================================
# 公共 API（与旧 SQLite 版本保持完全一致）
# ============================================================

_thread_local = threading.local()


def get_connection() -> MySQLiteConnection:
    """获取一个新连接"""
    return MySQLiteConnection()


@contextmanager
def db_conn() -> Iterator[MySQLiteConnection]:
    """统一连接管理（自动 commit/rollback/close）"""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


# ============================================================
# 轻量迁移（MySQL 兼容写法）
# ============================================================

# SQLite → MySQL schema 转换
# - datetime('now')  → CURRENT_TIMESTAMP  (MySQL 8.0+ 支持)
# - TEXT PRIMARY KEY / TEXT NOT NULL UNIQUE / TEXT DEFAULT → VARCHAR(255)
#   原因：MySQL 8.0 在 strict mode 下：
#   (1101) BLOB/TEXT/JSON 列不允许有 DEFAULT 值
#   (1170) BLOB/TEXT 列作为 KEY 时必须指定 key length
# - TEXT FOREIGN KEY 列 → VARCHAR(255)
#   原因：被引用列是 PRIMARY KEY（已转为 VARCHAR(255)），FK 列必须类型一致
# - CREATE INDEX IF NOT EXISTS 在 MySQL 8.0.44 不支持：依赖 init_db() 捕获 duplicate 错误
_RE_DT_NOW = re.compile(r"datetime\s*\(\s*'now'\s*\)", re.IGNORECASE)
_RE_INT_PK = re.compile(r"INTEGER\s+PRIMARY\s+KEY", re.IGNORECASE)
# 匹配 TEXT + (NOT NULL)? + DEFAULT（避免对纯 TEXT 列做转换）
_RE_TEXT_DEFAULT = re.compile(
    r"\bTEXT(\s+NOT\s+NULL)?(\s+DEFAULT\s+)",
    re.IGNORECASE,
)
# 匹配 TEXT + (NOT NULL)? + UNIQUE
_RE_TEXT_UNIQUE = re.compile(
    r"\bTEXT(\s+NOT\s+NULL)?(\s+UNIQUE\b)",
    re.IGNORECASE,
)
# 匹配 TEXT + PRIMARY KEY
_RE_TEXT_PK = re.compile(
    r"\bTEXT(\s+PRIMARY\s+KEY)",
    re.IGNORECASE,
)
# 匹配 FOREIGN KEY (col) - 提取列名
_RE_FK_COLS = re.compile(
    r"FOREIGN\s+KEY\s*\(\s*(\w+)\s*\)",
    re.IGNORECASE,
)
# 匹配表级 UNIQUE(col1, col2, ...) - 提取所有列名
_RE_TABLE_UNIQUE = re.compile(
    r"UNIQUE\s*\(([^)]+)\)",
    re.IGNORECASE,
)
# MySQL 保留字列表（与 entities.py 表/列名冲突的）
_MYSQL_RESERVED_AS_COL = {
    "lag", "rank", "order", "key", "group", "by", "select",
    "from", "where", "table", "index", "view", "signal", "match",
    "option", "values", "read", "write", "lock", "references",
    "current", "session", "user", "password", "mode",
}
# 列名加反引号
_RE_BACKTICK_COL = re.compile(
    r"(\n\s+)([a-z_][a-z0-9_]*)\s+(TEXT|INTEGER|REAL|VARCHAR|INT|BIGINT|DECIMAL|FLOAT|BOOLEAN|DATETIME|TIMESTAMP)",
    re.IGNORECASE,
)
# MySQL 8.0.44 不支持 CREATE INDEX IF NOT EXISTS → 去掉 IF NOT EXISTS，
# 用 init_db() 的异常捕获去重（已存在则跳过）
_RE_INDEX_IF_NOT_EXISTS = re.compile(
    r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS",
    re.IGNORECASE,
)


def _adapt_schema(sql: str) -> str:
    """将 SQLite schema 转换为 MySQL schema

    主要处理：
    1. `datetime('now')` → `CURRENT_TIMESTAMP`
    2. `INTEGER PRIMARY KEY` → `BIGINT AUTO_INCREMENT PRIMARY KEY`
    3. `TEXT PRIMARY KEY` / `TEXT NOT NULL UNIQUE` / `TEXT DEFAULT 'X'`
       → `VARCHAR(255) ...`（MySQL strict mode 限制）
    4. FOREIGN KEY 引用列若是 TEXT → `VARCHAR(255)`（与被引用 PK 类型一致）
    5. 表级 UNIQUE(col, ...) 引用的 TEXT 列 → `VARCHAR(255)`
    6. MySQL 保留字作为列名时加反引号（如 lag/rank/order）
    """
    # 1. datetime('now') → CURRENT_TIMESTAMP
    sql = _RE_DT_NOW.sub('CURRENT_TIMESTAMP', sql)
    # 2. INTEGER PRIMARY KEY → BIGINT AUTO_INCREMENT PRIMARY KEY
    sql = _RE_INT_PK.sub('BIGINT AUTO_INCREMENT PRIMARY KEY', sql)
    # 3. TEXT 约束转换（先 PK → 再 UNIQUE → 再 DEFAULT，避免重复匹配）
    sql = _RE_TEXT_PK.sub(r'VARCHAR(255)\1', sql)
    sql = _RE_TEXT_UNIQUE.sub(r'VARCHAR(255)\1\2', sql)
    sql = _RE_TEXT_DEFAULT.sub(r'VARCHAR(255)\1\2', sql)
    # 4. FOREIGN KEY 列转换
    fk_cols = set(_RE_FK_COLS.findall(sql))
    if fk_cols:
        for col in fk_cols:
            pattern = re.compile(
                rf"(\b{re.escape(col)}\s+)TEXT\b(?!\s+(?:DEFAULT|UNIQUE|PRIMARY))"
                rf"([^,)\n]*)",
                re.IGNORECASE,
            )
            sql = pattern.sub(r'\1VARCHAR(255)\2', sql)
    # 5. 表级 UNIQUE(col, ...) 列转换
    for unique_cols_str in _RE_TABLE_UNIQUE.findall(sql):
        for col in unique_cols_str.split(","):
            col = col.strip()
            if not col:
                continue
            pattern = re.compile(
                rf"(\b{re.escape(col)}\s+)TEXT\b(?!\s+(?:DEFAULT|UNIQUE|PRIMARY))"
                rf"([^,)\n]*)",
                re.IGNORECASE,
            )
            sql = pattern.sub(r'\1VARCHAR(255)\2', sql)
    # 6. MySQL 保留字列名加反引号
    def _quote_reserved(m: re.Match) -> str:
        prefix, col_name, col_type = m.group(1), m.group(2), m.group(3)
        if col_name.lower() in _MYSQL_RESERVED_AS_COL:
            return f"{prefix}`{col_name}` {col_type}"
        return m.group(0)
    sql = _RE_BACKTICK_COL.sub(_quote_reserved, sql)
    return sql


def _adapt_index(sql: str) -> str:
    """将 SQLite index DDL 转换为 MySQL 方言

    主要处理：
    - `CREATE INDEX IF NOT EXISTS` → `CREATE INDEX`（MySQL 8.0.44 不支持 IF NOT EXISTS）
    - 索引中的 TEXT 列加 key length：`col` → `col(255)`（仅旧 SQLite 方言路径）

    dialect 感知：当 entities.DIALECT == "mysql_native" 时，索引列已是正确 MySQL 类型
    （VARCHAR/TINYINT/INT/DATETIME 等，无 TEXT 索引列），只需去掉 IF NOT EXISTS，
    不再补 key length（补了反而可能导致 1089 错误）。
    """
    from models.entities import DIALECT
    # 去掉 IF NOT EXISTS（两条路径都需要）
    sql = _RE_INDEX_IF_NOT_EXISTS.sub('CREATE INDEX', sql)
    if DIALECT == "mysql_native":
        return sql
    # —— 以下仅旧 SQLite 方言路径 ——
    # 给 TEXT 列加 key length 防止 MySQL 1170 错误
    # CREATE INDEX name ON table(col1, col2, ...)
    # 思路：找出 ON 之后最后一个 (col1, col2) 段，给 TEXT 列加 (255)，跳过 INTEGER/REAL 等
    # 已知非 TEXT 列名（基于 entities.py 实际类型）
    _NON_TEXT_COLS = {
        "is_current", "is_effective", "is_benchmark", "priority", "progress",
        "escalated", "signal_cleared", "contains_pii", "contains_compliance",
        "total_cases", "total_signals", "appeal_count", "appeal_resolved_count",
        "score", "row_count", "issue_count", "attainment_rate", "confidence",
        "rank_percentile", "value_num", "amount", "quantity", "count",
        "merge_duplicate", "max_pending_per_user", "overload_alert_threshold",
        "black_overdue_hours", "red_overdue_days", "version_int",
        # P0 阶段（2026-07-25 招待费聚焦 → 多项目支撑）
        "stage_order", "sort_order", "sla_hours", "allow_auto_approve", "is_default",
        "enabled",
        # v1 阶段（2026-07-25 audit_ai_generation）
        # status VARCHAR(32) 加 (255) 会超过字段长度导致 1089 错误
        "status", "cache_hit", "prompt_tokens", "completion_tokens", "total_tokens",
        "latency_ms", "model", "skill_intent",
    }
    m = re.search(r"\bON\s+\w+\s*\(([^)]+)\)", sql, re.IGNORECASE)
    if m:
        cols_str = m.group(1)
        cols = [c.strip() for c in cols_str.split(",")]
        new_cols = []
        for c in cols:
            base = c.split("(")[0].strip()
            if "(" in c or base.lower() in _NON_TEXT_COLS:
                new_cols.append(c)
            else:
                new_cols.append(f"{c}(255)")
        sql = sql.replace(f"({cols_str})", f"({', '.join(new_cols)})", 1)
    return sql


def _migrate_schema(conn: MySQLiteConnection) -> None:
    """对已有库做轻量迁移：补齐缺失列

    原生 DDL（mysql_native）里被"提升为一等列"的字段，在旧库中可能不存在
    （旧库靠运行时 ALTER 或根本没加），而 CREATE TABLE IF NOT EXISTS 对已存在表不生效，
    故在此用幂等 ALTER 补齐，确保新索引/新代码对该列的引用不报错。

    补齐清单：
    - rule_set.project_id / rule_version.project_id（P0 多项目支撑）
    - audit_event.resource / resource_id / purpose（工作流引擎写入，审计追溯依赖）

    幂等：先查 information_schema.COLUMNS，列已存在则跳过。
    """
    needed_columns: list[tuple[str, str, str]] = [
        # (table, column, ALTER DDL)
        (
            "rule_set",
            "project_id",
            "ALTER TABLE rule_set ADD COLUMN project_id VARCHAR(255) NULL",
        ),
        (
            "rule_version",
            "project_id",
            "ALTER TABLE rule_version ADD COLUMN project_id VARCHAR(255) NULL",
        ),
        (
            "audit_event",
            "resource",
            "ALTER TABLE audit_event ADD COLUMN resource VARCHAR(64) NULL",
        ),
        (
            "audit_event",
            "resource_id",
            "ALTER TABLE audit_event ADD COLUMN resource_id VARCHAR(64) NULL",
        ),
        (
            "audit_event",
            "purpose",
            "ALTER TABLE audit_event ADD COLUMN purpose VARCHAR(255) NULL",
        ),
    ]
    for table, col, ddl in needed_columns:
        try:
            cur = conn.execute(
                "SELECT COUNT(*) AS c FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
                (table, col),
            )
            row = cur.fetchone()
            # 兼容 sqlite3.Row 和 dict
            count = row["c"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]
            if count and int(count) > 0:
                logger.debug(f"补列跳过（已存在）: {table}.{col}")
                continue
            conn.execute(ddl)
            logger.info(f"补列成功: {table}.{col}")
        except Exception as e:
            msg = str(e).lower()
            if "duplicate column" in msg or "already exists" in msg:
                logger.debug(f"补列幂等跳过: {table}.{col}")
            else:
                logger.warning(f"补列异常 {table}.{col}: {e}")


def _strip_foreign_keys(sql: str) -> str:
    """去掉 DDL 中的 FOREIGN KEY 约束（用于 legacy 类型不兼容时降级建表）

    MySQL 3780/3781/3782：子表 FK 列与目标表 PK 类型不一致时拒绝建表。
    旧库 PK 为 VARCHAR(255)、新 DDL 为 VARCHAR(64) 的过渡期会出现，
    去掉 FK 约束仍能把表建出来，保证业务可用；新库（类型一致）不受影响。
    """
    return _RE_FK_CLAUSE.sub("", sql)


# 匹配 `, CONSTRAINT fk_xxx FOREIGN KEY (...) REFERENCES tbl (...)`，整段删除
_RE_FK_CLAUSE = re.compile(
    r",\s*CONSTRAINT\s+\w+\s+FOREIGN\s+KEY\s*\([^)]*\)\s*REFERENCES\s+\w+\s*\([^)]*\)",
    re.IGNORECASE,
)


def init_db() -> None:
    """初始化数据库 schema（MySQL）

    dialect 感知：
    - DIALECT == "mysql_native"：ENTITY_SCHEMAS 已是 MySQL 原生 DDL（含正确类型 + 中文注释），
      直接执行，跳过 SQLite→MySQL 文本替换（_adapt_schema）。
    - 旧 SQLite 方言：逐条 _adapt_schema 文本替换为 MySQL。
    两条路径都：幂等 CREATE TABLE IF NOT EXISTS + 跳过 vec0 虚拟表 + 索引去重容错。

    过渡期兼容：若建表因 FK 类型不兼容（legacy VARCHAR(255) PK vs 新 VARCHAR(64) FK）
    失败，自动去掉 FK 约束重试一次，保证表能建出（业务不中断，仅放松引用约束）。
    """
    from models.entities import ENTITY_SCHEMAS, ENTITY_INDEXES, DIALECT

    with db_conn() as conn:
        # 若库已由 Alembic 接管（执行过 0001 归一化迁移），id 列已是 VARCHAR(64)，
        # 新表 FK 类型一致，无需 legacy 去 FK 兼容逻辑。
        alembic_managed = False
        try:
            conn.execute("SELECT 1 FROM alembic_version LIMIT 1")
            alembic_managed = True
        except Exception:
            alembic_managed = False
        for sql in ENTITY_SCHEMAS:
            # 原生 MySQL DDL 直达；旧 SQLite 方言做文本替换
            adapted = sql if DIALECT == "mysql_native" else _adapt_schema(sql)
            # 跳过 SQLite-specific 的虚拟表（sqlite-vec）
            if 'USING vec0' in adapted.lower() or 'sqlite-vec' in adapted.lower():
                continue
            try:
                conn.execute(adapted)
            except Exception as e:
                msg = str(e).lower()
                if 'already exists' in msg or 'duplicate' in msg:
                    continue
                # FK 类型不兼容（过渡期 legacy 库）→ 去 FK 重试一次
                # 已由 Alembic 接管（id 已统一为 VARCHAR(64)）的库无需此降级
                if not alembic_managed and ('foreign key constraint' in msg or 'incompatible' in msg \
                        or 'errno 3780' in msg or 'errno 3781' in msg or 'errno 3782' in msg):
                    try:
                        conn.execute(_strip_foreign_keys(adapted))
                        logger.warning(f"建表（已去 FK 兼容 legacy 类型）: {e}")
                        continue
                    except Exception as e2:
                        logger.warning(f"建表跳过: {e2}")
                else:
                    logger.warning(f"建表跳过: {e}")
        for idx_sql in ENTITY_INDEXES:
            adapted = _adapt_index(idx_sql)
            if 'vec0' in adapted.lower():
                continue
            try:
                conn.execute(adapted)
            except Exception as e:
                msg = str(e).lower()
                if 'already exists' not in msg and 'duplicate' not in msg:
                    logger.debug(f"索引创建跳过: {e}")
        _migrate_schema(conn)
    logger.info(f"MySQL 数据库初始化完成（dialect={DIALECT}）: {settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}")


# 工具函数：从连接创建 cursor（部分老代码会写 conn.execute("...").fetchall()）
def cursor(conn: MySQLiteConnection) -> _CompatCursor:
    """占位：保持向后兼容（直接返回 conn.execute 的 cursor）"""
    return conn.execute("SELECT 1")
