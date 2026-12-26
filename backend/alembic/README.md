# 数据库迁移（Alembic）

## 现状
本项目 schema 由 `models/entities.py` 的 **raw SQL DDL 字符串**（`DIALECT="mysql_native"`）描述，
**未使用 SQLAlchemy ORM 声明模型**。因此 Alembic 仅作为迁移**执行器**：

- 迁移文件用手写 SQL（`op.get_bind().execute(...)`）实现；
- **不启用 autogenerate**（没有 `MetaData` 可对比）；
- 新表仍由 `init_db()` 负责首次建表；Alembic 负责**演进已有库**。

## 配置
- `alembic.ini`：`script_location = alembic`，`prepend_sys_path = .`。
- `alembic/env.py`：用 `utils.config.settings`（`DB_HOST/PORT/USER/PASSWORD/NAME`）动态构建
  `mysql+pymysql://...` 连接串，**不在此硬编码凭据**。

## 常用命令（在 `backend/` 目录执行）
```bash
# 应用全部迁移到最新版本
python -m alembic upgrade head

# 回退一个版本前先核对迁移清单和备份
python -m alembic downgrade -1

# 查看当前版本
python -m alembic current

# 查看迁移历史
python -m alembic history
```

## 新库与已有库

空库先在 `backend/` 下执行 `python -c 'from models.database import init_db; init_db()'` 创建当前表结构，再运行 `python -m alembic upgrade head` 记录版本并应用迁移。已有库在备份后直接运行 `python -m alembic upgrade head`，再启动新代码。演练时使用独立的空库和已有库备份，分别发起诊断、查询证据、发布诊断卡并执行复算验证。

## 迁移清单
| 版本 | 说明 |
| --- | --- |
| `0001_normalize_ids` | 将 legacy 库所有 id 类 `VARCHAR(255)` 列归一化为 `VARCHAR(64)`，与 `entities.py` 原生 DDL 对齐，使外键类型一致。内置「值长度安全校验」与可逆 downgrade。 |
| `0002_drop_foreign_keys` | 移除历史外键。降级不会重建外键。 |
| `0003_drop_feature_tables` | 删除已下线的功能表。数据从备份恢复。 |
| `0004_diagnostic_run_inputs` | 增加诊断提交键、重试来源、冻结规则、冻结输入与快照引用。降级会删除这些新增字段及其中的数据。 |

## 重要提醒
- 迁移会 `ALTER` 列类型，执行前**务必对数据库做备份**。
- 迁移在改列前校验 `MAX(CHAR_LENGTH) <= 64`，若存在超长值会**整体中止**而非截断。
- `0001` 调整列后会重建历史外键。继续应用 `0002` 时会移除这些外键。
- 新增迁移：复制 `versions/0001_normalize_varchar_ids.py` 模板，设置 `down_revision`，
  在 `upgrade()/downgrade()` 中手写 SQL。
