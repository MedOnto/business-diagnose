"""数据库实体 DDL 定义（MySQL 原生 · 类型优化 + 中文注释版）

2026-07-25 重构要点（修复"字段大量使用 TEXT / 缺注释"问题）：
- 原 entities.py 用 SQLite 方言写出 TEXT 字段，运行时靠 models.database._adapt_schema
  在内存里转成 MySQL；导致：PK/枚举/外键全是 VARCHAR(255)，时间字段是 TEXT，
  且完全没有中文注释，可读性、索引效率、可维护性都很差。
- 本文件直接写出 MySQL 原生 DDL：
  * ID：VARCHAR(64)（兼容 ULID 26 位 / UUID 36 位），外键列同宽
  * 枚举/状态/代码：VARCHAR(32~128)，并 COMMENT 列出允许值
  * 布尔：TINYINT(1)
  * 整数计数/阈值：INT；超大数：BIGINT
  * 浮点/比率/金额：DOUBLE（金额列后续可升级 DECIMAL，见优化方案）
  * 时间：DATETIME（默认 CURRENT_TIMESTAMP，updated_at 自动更新）
  * 长文本/JSON：TEXT / MEDIUMTEXT，并 COMMENT 标明"JSON 字符串"等内容约定
  * 每张表、每个字段都加中文 COMMENT
- 补全此前靠运行时 ALTER 补齐的列（rule_set.project_id / rule_version.project_id /

dialect 标记：database.init_db 检测到 DIALECT == "mysql_native" 后，跳过 SQLite→MySQL 文本替换，
直接执行本文件 DDL（保持 CREATE TABLE IF NOT EXISTS 幂等 + vec0 跳过）。
"""
from __future__ import annotations

# ============================================================
# dialect 标记：native MySQL DDL（跳过 database._adapt_schema 文本替换）
# ============================================================
DIALECT = "mysql_native"

# 通用字段后缀（每张业务表都带）
_META = """
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间'
"""


ENTITY_SCHEMAS: list[str] = [
    # ============================================================
    # 一、主数据码表
    # ============================================================

    # 1. 人员主数据
    f"""
    CREATE TABLE IF NOT EXISTS person (
        id VARCHAR(64) NOT NULL COMMENT '人员ID（ULID）',
        person_code VARCHAR(64) NOT NULL COMMENT '人员业务编码',
        name VARCHAR(128) NOT NULL COMMENT '姓名',
        employee_id VARCHAR(64) COMMENT '工号',
        position_type VARCHAR(64) COMMENT '岗位类型',
        business_line VARCHAR(64) COMMENT '业务线',
        status VARCHAR(32) DEFAULT 'ACTIVE' COMMENT '状态：ACTIVE/INACTIVE/LEFT',
        joined_at DATETIME COMMENT '入职时间',
        left_at DATETIME COMMENT '离职时间',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_person_code (person_code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='人员主数据（企业统一 person_id）'
    """,

    # 2. 组织树（大区/区域/地区/标杆医院 4 层）
    f"""
    CREATE TABLE IF NOT EXISTS organization (
        id VARCHAR(64) NOT NULL COMMENT '组织ID',
        org_code VARCHAR(64) NOT NULL COMMENT '组织编码',
        name VARCHAR(128) NOT NULL COMMENT '组织名称',
        org_level VARCHAR(32) NOT NULL COMMENT '组织层级：BIG_REGION/REGION/DISTRICT/HOSPITAL',
        parent_id VARCHAR(64) COMMENT '父组织ID',
        business_line VARCHAR(64) COMMENT '业务线',
        status VARCHAR(32) DEFAULT 'ACTIVE' COMMENT '状态：ACTIVE/INACTIVE',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_org_code (org_code),
        KEY idx_org_parent (parent_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='组织树（大区/区域/地区/标杆医院 4 层）'
    """,

    # 3. 医院主数据
    f"""
    CREATE TABLE IF NOT EXISTS hospital (
        id VARCHAR(64) NOT NULL COMMENT '医院ID',
        hospital_code VARCHAR(64) NOT NULL COMMENT '医院编码',
        name VARCHAR(128) NOT NULL COMMENT '医院名称',
        province VARCHAR(64) COMMENT '省份',
        city VARCHAR(64) COMMENT '城市',
        tier VARCHAR(32) COMMENT '医院等级：三甲/三乙/二甲...',
        is_benchmark TINYINT(1) DEFAULT 0 COMMENT '是否标杆医院：0否/1是',
        market_maturity VARCHAR(32) COMMENT '市场成熟度',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_hospital_code (hospital_code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='医院主数据'
    """,

    # 4. 品种主数据
    f"""
    CREATE TABLE IF NOT EXISTS product (
        id VARCHAR(64) NOT NULL COMMENT '品种ID',
        product_code VARCHAR(64) NOT NULL COMMENT '品种编码',
        name VARCHAR(128) NOT NULL COMMENT '品种名称',
        business_line VARCHAR(64) COMMENT '业务线',
        lifecycle_stage VARCHAR(32) COMMENT '生命周期阶段',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_product_code (product_code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='品种（产品）主数据'
    """,

    # 5. 岗位字典
    f"""
    CREATE TABLE IF NOT EXISTS position_dict (
        id VARCHAR(64) NOT NULL COMMENT '岗位ID',
        code VARCHAR(64) NOT NULL COMMENT '岗位编码',
        name VARCHAR(128) NOT NULL COMMENT '岗位名称',
        role_level VARCHAR(32) COMMENT '角色层级',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_position_code (code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='岗位字典'
    """,

    # 6. 费用类别码表
    f"""
    CREATE TABLE IF NOT EXISTS fee_category (
        id VARCHAR(64) NOT NULL COMMENT '费用类别ID',
        code VARCHAR(64) NOT NULL COMMENT '费用类别编码',
        name VARCHAR(128) NOT NULL COMMENT '费用类别名称',
        parent_id VARCHAR(64) COMMENT '父类别ID',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_fee_category_code (code)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='费用类别码表'
    """,

    # ============================================================
    # 二、诊断项目与版本
    # ============================================================

    # 7. 诊断项目主数据
    f"""
    CREATE TABLE IF NOT EXISTS diagnostic_project (
        id VARCHAR(64) NOT NULL COMMENT '项目ID',
        code VARCHAR(64) NOT NULL COMMENT '项目编码',
        name VARCHAR(128) NOT NULL COMMENT '项目名称',
        owner VARCHAR(64) COMMENT '负责人',
        project_type VARCHAR(32) DEFAULT 'ENTERTAINMENT' COMMENT '项目类型：ENTERTAINMENT/TESTA...',
        domain_scope VARCHAR(255) COMMENT '域范围（逗号分隔的域代码）',
        lifecycle VARCHAR(32) COMMENT '生命周期阶段',
        status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '状态：DRAFT/ACTIVE/ARCHIVED',
        description TEXT COMMENT '项目说明',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_project_code (code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断项目主数据'
    """,

    # 8. 项目版本（十字段规格）
    f"""
    CREATE TABLE IF NOT EXISTS project_version (
        id VARCHAR(64) NOT NULL COMMENT '项目版本ID',
        project_id VARCHAR(64) NOT NULL COMMENT '关联项目ID',
        version VARCHAR(64) NOT NULL COMMENT '版本号',
        ten_field_spec TEXT NOT NULL COMMENT '项目版本十字段规格（JSON 字符串）',
        effective_from DATETIME COMMENT '生效开始时间',
        effective_to DATETIME COMMENT '生效结束时间',
        approval_status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '审批状态：DRAFT/APPROVED/REJECTED',
        approved_by VARCHAR(64) COMMENT '审批人',
        approved_at DATETIME COMMENT '审批时间',
        status VARCHAR(32) DEFAULT 'ACTIVE' COMMENT '状态：ACTIVE/INACTIVE',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_pv (project_id, version)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断项目版本（十字段规格不可变配置）'
    """,

    # 9. 诊断对象范围 + 豁免规则
    f"""
    CREATE TABLE IF NOT EXISTS subject_scope (
        id VARCHAR(64) NOT NULL COMMENT '范围ID',
        project_version_id VARCHAR(64) NOT NULL COMMENT '关联项目版本ID',
        org_level VARCHAR(32) NOT NULL COMMENT '组织层级',
        selector VARCHAR(255) NOT NULL COMMENT '选择器表达式',
        exemption_policy TEXT COMMENT '豁免策略（JSON 字符串）',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断对象范围 + 豁免规则'
    """,

    # 10. 诊断对象（人/组织/医院/品种 或组合）
    f"""
    CREATE TABLE IF NOT EXISTS subject (
        id VARCHAR(64) NOT NULL COMMENT '对象ID',
        subject_type VARCHAR(32) NOT NULL COMMENT '对象类型：PERSON/ORG/HOSPITAL/PRODUCT',
        master_id VARCHAR(64) NOT NULL COMMENT '主数据ID',
        org_snapshot_id VARCHAR(64) COMMENT '组织快照ID',
        person_id VARCHAR(64) COMMENT '人员ID',
        org_id VARCHAR(64) COMMENT '组织ID',
        hospital_id VARCHAR(64) COMMENT '医院ID',
        product_id VARCHAR(64) COMMENT '品种ID',
        {_META},
        PRIMARY KEY (id),
        KEY idx_subject_person (person_id),
        KEY idx_subject_org (org_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断对象（人/组织/医院/品种或组合）'
    """,

    # ============================================================
    # 三、组织与定岗（SCD2）
    # ============================================================

    # 11. 组织树快照
    f"""
    CREATE TABLE IF NOT EXISTS organization_snapshot (
        id VARCHAR(64) NOT NULL COMMENT '快照ID',
        tree_version VARCHAR(64) NOT NULL COMMENT '组织树版本',
        effective_at DATETIME NOT NULL COMMENT '生效时间',
        frozen_tree_json MEDIUMTEXT NOT NULL COMMENT '冻结的组织树（JSON 字符串）',
        {_META},
        PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='组织树快照（运行时绑定，解决调岗/离职/借调）'
    """,

    # 12. 定岗关系（SCD2）
    f"""
    CREATE TABLE IF NOT EXISTS position_assignment (
        id VARCHAR(64) NOT NULL COMMENT '定岗关系ID',
        person_id VARCHAR(64) NOT NULL COMMENT '人员ID',
        org_id VARCHAR(64) COMMENT '组织ID',
        position_code VARCHAR(64) COMMENT '岗位编码',
        hospital_ids VARCHAR(255) COMMENT '分管医院ID列表（逗号分隔）',
        product_ids VARCHAR(255) COMMENT '分管的品种ID列表（逗号分隔）',
        valid_from DATETIME NOT NULL COMMENT '有效开始时间',
        valid_to DATETIME COMMENT '有效结束时间（NULL 表示当前有效）',
        is_current TINYINT(1) DEFAULT 1 COMMENT '是否当前有效：0否/1是',
        {_META},
        PRIMARY KEY (id),
        KEY idx_pa_person (person_id, is_current)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='定岗关系（SCD2：时间区间内的岗位/组织/医院/品种分管）'
    """,

    # ============================================================
    # 四、数据契约与质量
    # ============================================================

    # 13. 数据契约
    f"""
    CREATE TABLE IF NOT EXISTS data_contract (
        id VARCHAR(64) NOT NULL COMMENT '契约ID',
        source VARCHAR(64) NOT NULL COMMENT '数据源系统',
        schema_version VARCHAR(64) NOT NULL COMMENT 'Schema 版本',
        owner VARCHAR(64) COMMENT '负责人',
        sla VARCHAR(64) COMMENT 'SLA 约定',
        sensitivity VARCHAR(32) COMMENT '敏感度：PUBLIC/INTERNAL/CONFIDENTIAL',
        schema_definition MEDIUMTEXT COMMENT '契约定义（JSON 字符串）',
        {_META},
        PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据契约'
    """,

    # 14. 采集批次
    f"""
    CREATE TABLE IF NOT EXISTS ingestion_batch (
        id VARCHAR(64) NOT NULL COMMENT '批次ID',
        contract_id VARCHAR(64) NOT NULL COMMENT '关联数据契约ID',
        period VARCHAR(64) NOT NULL COMMENT '数据周期',
        checksum VARCHAR(64) COMMENT '校验和',
        row_count INT COMMENT '行数',
        status VARCHAR(32) DEFAULT 'REGISTERED' COMMENT '状态：REGISTERED/QUALIFIED/REJECTED',
        ingested_at DATETIME COMMENT '入库时间',
        {_META},
        PRIMARY KEY (id),
        KEY idx_batch_contract (contract_id, period)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采集批次'
    """,

    # 15. 数据质量结果
    f"""
    CREATE TABLE IF NOT EXISTS data_quality_result (
        id VARCHAR(64) NOT NULL COMMENT '质量结果ID',
        batch_id VARCHAR(64) NOT NULL COMMENT '关联批次ID',
        rule_id VARCHAR(64) COMMENT '质量规则ID',
        score DOUBLE COMMENT '质量得分（0-100）',
        issue_count INT COMMENT '问题数',
        decision VARCHAR(32) COMMENT '决策：PASS/WARN/BLOCK',
        details MEDIUMTEXT COMMENT '明细（JSON 字符串）',
        checked_at DATETIME COMMENT '检查时间',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据质量结果'
    """,

    # ============================================================
    # 五、指标定义与快照
    # ============================================================

    # 16. 指标定义
    f"""
    CREATE TABLE IF NOT EXISTS metric_definition (
        id VARCHAR(64) NOT NULL COMMENT '指标定义ID',
        metric_code VARCHAR(64) NOT NULL COMMENT '指标业务码',
        name VARCHAR(128) NOT NULL COMMENT '指标名称',
        domain VARCHAR(32) NOT NULL COMMENT '所属域：D1_INCOME/D2_FEE/...（12 域）',
        expression TEXT NOT NULL COMMENT '指标公式（DSL 字符串）',
        grain VARCHAR(32) COMMENT '粒度：MONTH/QUARTER/YEAR',
        unit VARCHAR(32) COMMENT '计量单位',
        owner VARCHAR(64) COMMENT '负责人',
        version VARCHAR(64) NOT NULL COMMENT '指标版本（通常等于 project_version_id）',
        description TEXT COMMENT '指标说明',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_metric_code (metric_code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='指标定义（公式/粒度/单位/Owner/版本）'
    """,

    # 17. 指标快照 + 血缘
    f"""
    CREATE TABLE IF NOT EXISTS metric_snapshot (
        id VARCHAR(64) NOT NULL COMMENT '快照ID',
        run_id VARCHAR(64) COMMENT '关联诊断运行ID',
        subject_id VARCHAR(64) COMMENT '对象ID',
        metric_id VARCHAR(64) NOT NULL COMMENT '关联指标定义ID',
        period VARCHAR(64) COMMENT '数据周期',
        value DOUBLE COMMENT '指标值',
        lineage TEXT COMMENT '指标血缘（JSON 字符串）',
        source_batch_id VARCHAR(64) COMMENT '来源批次ID',
        formula_version VARCHAR(64) COMMENT '公式版本',
        org_snapshot_id VARCHAR(64) COMMENT '组织快照ID',
        time_grain VARCHAR(32) COMMENT '时间粒度',
        {_META},
        PRIMARY KEY (id),
        KEY idx_ms_subject (subject_id, metric_id),
        KEY idx_ms_run (run_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='指标快照 + 血缘（诊断时指标值及来源链路）'
    """,

    # ============================================================
    # 六、规则库
    # ============================================================

    # 18. 规则集
    f"""
    CREATE TABLE IF NOT EXISTS rule_set (
        id VARCHAR(64) NOT NULL COMMENT '规则集ID',
        code VARCHAR(64) NOT NULL COMMENT '规则集编码',
        name VARCHAR(128) NOT NULL COMMENT '规则集名称',
        domain VARCHAR(32) COMMENT '所属域',
        layer VARCHAR(32) NOT NULL COMMENT '规则层：L1/L2/L3/L4',
        description TEXT COMMENT '规则集说明',
        project_id VARCHAR(64) COMMENT '项目ID（NULL=全局共享）',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_ruleset_code (code),
        KEY idx_ruleset_project (project_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='规则集'
    """,

    # 19. 规则版本（DSL + 生效区间）
    f"""
    CREATE TABLE IF NOT EXISTS rule_version (
        id VARCHAR(64) NOT NULL COMMENT '规则版本ID',
        ruleset_id VARCHAR(64) NOT NULL COMMENT '关联规则集ID',
        version VARCHAR(64) NOT NULL COMMENT '版本号',
        dsl MEDIUMTEXT NOT NULL COMMENT '规则 DSL',
        effective_from DATETIME COMMENT '生效开始时间',
        effective_to DATETIME COMMENT '生效结束时间',
        approval_status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '审批状态：DRAFT/APPROVED/RETIRED',
        approved_by VARCHAR(64) COMMENT '审批人',
        approved_at DATETIME COMMENT '审批时间',
        change_note TEXT COMMENT '变更说明',
        project_id VARCHAR(64) COMMENT '项目ID（NULL=全局共享）',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_rv (ruleset_id, version),
        KEY idx_rv_project (project_id, approval_status)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='规则版本（DSL/决策表 + 生效区间）'
    """,

    # 20. 规则执行记录
    f"""
    CREATE TABLE IF NOT EXISTS rule_execution (
        id VARCHAR(64) NOT NULL COMMENT '规则执行ID',
        run_id VARCHAR(64) COMMENT '关联诊断运行ID',
        rule_version_id VARCHAR(64) NOT NULL COMMENT '关联规则版本ID',
        subject_id VARCHAR(64) COMMENT '对象ID',
        inputs_hash VARCHAR(64) COMMENT '输入哈希（可复算）',
        frozen_context MEDIUMTEXT COMMENT '本次规则求值输入',
        frozen_dsl MEDIUMTEXT COMMENT '本次执行使用的规则 DSL',
        outputs MEDIUMTEXT COMMENT '规则输出（JSON 字符串）',
        evidence MEDIUMTEXT COMMENT '证据（JSON 字符串）',
        executed_at DATETIME COMMENT '执行时间',
        {_META},
        PRIMARY KEY (id),
        KEY idx_re_run (run_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='规则执行记录（可复算命中）'
    """,

    # ============================================================
    # 七、诊断运行与信号
    # ============================================================

    # 21. 诊断运行
    f"""
    CREATE TABLE IF NOT EXISTS diagnostic_run (
        id VARCHAR(64) NOT NULL COMMENT '诊断运行ID',
        project_version_id VARCHAR(64) NOT NULL COMMENT '关联项目版本ID',
        period VARCHAR(64) NOT NULL COMMENT '诊断周期',
        requested_by VARCHAR(64) COMMENT '发起人ID',
        idempotency_key VARBINARY(256) COMMENT '提交幂等键',
        original_run_id VARCHAR(64) COMMENT '重试来源运行ID',
        org_snapshot_id VARCHAR(64) COMMENT '本次组织快照ID',
        result_reason VARCHAR(255) COMMENT '运行结果原因',
        scope_id VARCHAR(64) COMMENT '范围ID',
        scope VARCHAR(255) COMMENT '范围描述',
        status VARCHAR(32) DEFAULT 'PENDING' COMMENT '状态：PENDING/RUNNING/DIAGNOSED/PUBLISHED',
        model_version VARCHAR(64) COMMENT '模型版本',
        started_at DATETIME COMMENT '开始时间',
        completed_at DATETIME COMMENT '完成时间',
        progress INT DEFAULT 0 COMMENT '进度（0-100）',
        error_msg TEXT COMMENT '错误信息',
        trace_id VARCHAR(64) COMMENT '追踪ID',
        {_META},
        PRIMARY KEY (id),
        UNIQUE KEY uk_run_request (requested_by, idempotency_key),
        KEY idx_run_pv (project_version_id, period)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断运行'
    """,

    # 22. 单域单对象信号
    f"""
    CREATE TABLE IF NOT EXISTS diagnostic_signal (
        id VARCHAR(64) NOT NULL COMMENT '信号ID',
        run_id VARCHAR(64) NOT NULL COMMENT '关联诊断运行ID',
        subject_id VARCHAR(64) NOT NULL COMMENT '对象ID',
        domain VARCHAR(32) NOT NULL COMMENT '所属域',
        `level` VARCHAR(32) COMMENT '信号级别',
        color VARCHAR(32) COMMENT '灯色：GREEN/YELLOW/RED/BLACK',
        severity VARCHAR(32) COMMENT '严重度',
        classification VARCHAR(32) COMMENT '分类：RISK/NORMAL',
        response_level VARCHAR(32) COMMENT '响应级别：P0/P1/P2/P3',
        metric_snapshot_id VARCHAR(64) COMMENT '关联指标快照ID',
        rule_execution_id VARCHAR(64) COMMENT '关联规则执行ID',
        evidence MEDIUMTEXT COMMENT '信号证据（JSON 字符串）',
        manual_color VARCHAR(32) COMMENT '人工修正灯色',
        manual_note TEXT COMMENT '人工修正说明',
        manual_decided_by VARCHAR(64) COMMENT '人工修正人',
        manual_decided_at DATETIME COMMENT '人工修正时间',
        {_META},
        PRIMARY KEY (id),
        KEY idx_signal_run (run_id, subject_id),
        KEY idx_signal_domain (domain, color)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='单域单对象信号'
    """,

    # 23. 跨域关联/根因候选
    f"""
    CREATE TABLE IF NOT EXISTS cross_domain_finding (
        id VARCHAR(64) NOT NULL COMMENT '跨域发现ID',
        run_id VARCHAR(64) NOT NULL COMMENT '关联诊断运行ID',
        subject_id VARCHAR(64) COMMENT '对象ID',
        signal_ids VARCHAR(255) NOT NULL COMMENT '关联信号ID列表（逗号分隔）',
        hypothesis TEXT COMMENT '根因假设',
        `lag` VARCHAR(64) COMMENT '滞后期',
        evidence MEDIUMTEXT COMMENT '证据（JSON 字符串）',
        confidence DOUBLE COMMENT '置信度（0-1）',
        finding_type VARCHAR(32) COMMENT '发现类型',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='跨域关联/根因候选'
    """,

    # ============================================================
    # 八、诊断卡与报告
    # ============================================================

    # 24. 诊断卡容器
    f"""
    CREATE TABLE IF NOT EXISTS diagnostic_case (
        id VARCHAR(64) NOT NULL COMMENT '诊断卡ID',
        run_id VARCHAR(64) NOT NULL COMMENT '关联诊断运行ID',
        subject_id VARCHAR(64) NOT NULL COMMENT '对象ID',
        subject_type VARCHAR(32) DEFAULT 'PERSON' COMMENT '对象类型：PERSON/ORG/HOSPITAL',
        case_code VARCHAR(64) COMMENT '诊断卡业务码',
        report_template VARCHAR(64) COMMENT '报告模板',
        overall_color VARCHAR(32) COMMENT '整体灯色',
        classification VARCHAR(32) COMMENT '分类：RISK/NORMAL',
        response_level VARCHAR(32) COMMENT '响应级别',
        workflow_state VARCHAR(32) DEFAULT 'DRAFT' COMMENT '工作流状态',
        input_snapshot_ids MEDIUMTEXT COMMENT '本次诊断使用的指标快照ID列表',
        status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '状态：DRAFT/PUBLISHED/CLOSED',
        published_at DATETIME COMMENT '发布时间',
        manual_color VARCHAR(32) COMMENT '人工修正灯色',
        manual_note TEXT COMMENT '人工修正说明',
        manual_decided_by VARCHAR(64) COMMENT '人工修正人',
        manual_decided_at DATETIME COMMENT '人工修正时间',
        {_META},
        PRIMARY KEY (id),
        KEY idx_case_run (run_id),
        KEY idx_case_subject (subject_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断卡容器'
    """,

    # 25. 报告制品
    f"""
    CREATE TABLE IF NOT EXISTS report_artifact (
        id VARCHAR(64) NOT NULL COMMENT '报告制品ID',
        case_id VARCHAR(64) COMMENT '关联诊断卡ID',
        run_id VARCHAR(64) COMMENT '关联诊断运行ID',
        format VARCHAR(32) NOT NULL COMMENT '格式：HTML/PDF/JSON/WORD',
        object_uri VARCHAR(255) COMMENT '对象存储URI',
        content MEDIUMTEXT COMMENT '报告内容',
        content_hash VARCHAR(64) COMMENT '内容哈希',
        {_META},
        PRIMARY KEY (id),
        KEY idx_ra_case (case_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='报告制品（HTML/PDF/JSON）'
    """,

    # 新增：诊断卡评论（AI 解释 / 人工审核意见）
    # 原 skills 向不存在的 case_comment 表写入 → 静默失败；此处补全。
    f"""
    CREATE TABLE IF NOT EXISTS case_comment (
        id VARCHAR(64) NOT NULL COMMENT '评论ID',
        case_id VARCHAR(64) NOT NULL COMMENT '关联诊断卡ID',
        content MEDIUMTEXT COMMENT '评论内容',
        comment_type VARCHAR(32) DEFAULT 'AI_EXPLANATION' COMMENT '评论类型：AI_EXPLANATION/USER/HUMAN_REVIEW',
        author_type VARCHAR(32) DEFAULT 'system-ai' COMMENT '作者类型：system-ai/user',
        trace_id VARCHAR(64) COMMENT '追踪ID',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        PRIMARY KEY (id),
        KEY idx_case_comment_case (case_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='诊断卡评论（AI解释/人工审核意见）'
    """,

    # ============================================================
    # 九、工作流与任务
    # ============================================================

    # 26. PDCA 流程实例
    f"""
    CREATE TABLE IF NOT EXISTS workflow_instance (
        id VARCHAR(64) NOT NULL COMMENT '工作流实例ID',
        case_id VARCHAR(64) NOT NULL COMMENT '关联诊断卡ID',
        template_version VARCHAR(64) COMMENT '审批流模板版本',
        state VARCHAR(32) DEFAULT 'DRAFT' COMMENT '状态（11 态）',
        flow_type VARCHAR(32) COMMENT '流类型：C/A/B',
        sla_deadline DATETIME COMMENT 'SLA 截止时间',
        escalated TINYINT(1) DEFAULT 0 COMMENT '是否升级：0否/1是',
        {_META},
        PRIMARY KEY (id),
        KEY idx_wi_case (case_id),
        KEY idx_wi_state (state)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PDCA 流程实例'
    """,

    # 27. 待办与通知
    f"""
    CREATE TABLE IF NOT EXISTS task (
        id VARCHAR(64) NOT NULL COMMENT '待办ID',
        workflow_id VARCHAR(64) COMMENT '关联工作流实例ID',
        case_id VARCHAR(64) COMMENT '关联诊断卡ID',
        assignee VARCHAR(64) NOT NULL COMMENT '处理人',
        action VARCHAR(64) NOT NULL COMMENT '动作',
        due_at DATETIME COMMENT '截止时间',
        status VARCHAR(32) DEFAULT 'PENDING' COMMENT '状态：PENDING/DONE/CANCELLED',
        priority VARCHAR(32) COMMENT '优先级：P0/P1/P2/P3',
        payload MEDIUMTEXT COMMENT '待办载荷（JSON 字符串）',
        completed_at DATETIME COMMENT '完成时间',
        {_META},
        PRIMARY KEY (id),
        KEY idx_task_assignee (assignee, status),
        KEY idx_task_workflow (workflow_id, status)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='待办与通知'
    """,

    # ============================================================
    # 十、申诉与改进
    # ============================================================

    # 28. 申诉及裁决
    f"""
    CREATE TABLE IF NOT EXISTS appeal (
        id VARCHAR(64) NOT NULL COMMENT '申诉ID',
        case_id VARCHAR(64) NOT NULL COMMENT '关联诊断卡ID',
        appellant VARCHAR(64) NOT NULL COMMENT '申诉人',
        reason TEXT COMMENT '申诉理由',
        evidence MEDIUMTEXT COMMENT '申诉证据（JSON 字符串）',
        status VARCHAR(32) DEFAULT 'NO_APPEAL' COMMENT '状态：NO_APPEAL/APPEALING/UPHELD/REJECTED',
        decision TEXT COMMENT '裁决结论',
        decided_by VARCHAR(64) COMMENT '裁决人',
        decided_at DATETIME COMMENT '裁决时间',
        comment TEXT COMMENT '裁决说明',
        {_META},
        PRIMARY KEY (id),
        KEY idx_appeal_case (case_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='申诉及裁决'
    """,

    # 29. 根因
    f"""
    CREATE TABLE IF NOT EXISTS root_cause (
        id VARCHAR(64) NOT NULL COMMENT '根因ID',
        case_id VARCHAR(64) COMMENT '关联诊断卡ID',
        taxonomy_code VARCHAR(64) COMMENT '根因分类码',
        description TEXT COMMENT '根因描述',
        evidence MEDIUMTEXT COMMENT '根因证据（JSON 字符串）',
        confirmed_by VARCHAR(64) COMMENT '确认人',
        confirmed_at DATETIME COMMENT '确认时间',
        status VARCHAR(32) DEFAULT 'CANDIDATE' COMMENT '状态：CANDIDATE/CONFIRMED',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='根因'
    """,

    # 30. 改进计划
    f"""
    CREATE TABLE IF NOT EXISTS improvement_plan (
        id VARCHAR(64) NOT NULL COMMENT '改进计划ID',
        case_id VARCHAR(64) NOT NULL COMMENT '关联诊断卡ID',
        owner VARCHAR(64) NOT NULL COMMENT '负责人',
        smart_items MEDIUMTEXT COMMENT 'SMART 项（JSON 字符串）',
        due_at DATETIME COMMENT '截止时间',
        approval_status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '审批状态：DRAFT/APPROVED/REJECTED',
        approved_by VARCHAR(64) COMMENT '审批人',
        approved_at DATETIME COMMENT '审批时间',
        status VARCHAR(32) DEFAULT 'PENDING' COMMENT '状态：PENDING/IN_PROGRESS/CLOSED',
        checkpoint_at DATETIME COMMENT '阶段检查点时间',
        attainment_rate DOUBLE COMMENT '达成率（0-1）',
        signal_cleared TINYINT(1) DEFAULT 0 COMMENT '信号是否解除：0否/1是',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='改进计划（PDCA 阶段验收）'
    """,

    # 31. 计划动作 + checkpoint
    f"""
    CREATE TABLE IF NOT EXISTS plan_action (
        id VARCHAR(64) NOT NULL COMMENT '计划动作ID',
        plan_id VARCHAR(64) NOT NULL COMMENT '关联改进计划ID',
        target_metric VARCHAR(64) COMMENT '目标指标',
        baseline DOUBLE COMMENT '基线值',
        target DOUBLE COMMENT '目标值',
        actual DOUBLE COMMENT '实际值',
        checkpoint_at DATETIME COMMENT '检查点时间',
        note TEXT COMMENT '说明',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='计划动作 + checkpoint'
    """,

    # 32. 次月复核
    f"""
    CREATE TABLE IF NOT EXISTS review (
        id VARCHAR(64) NOT NULL COMMENT '复核ID',
        case_id VARCHAR(64) NOT NULL COMMENT '关联诊断卡ID',
        appeal_result VARCHAR(32) COMMENT '申诉结果',
        attainment DOUBLE COMMENT '达成率',
        closure_status VARCHAR(32) COMMENT '闭环状态',
        review_period VARCHAR(64) COMMENT '复核周期',
        reviewer VARCHAR(64) COMMENT '复核人',
        comment TEXT COMMENT '复核说明',
        {_META},
        PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='次月复核'
    """,

    # ============================================================

    # 十二、权限与审计
    # ============================================================

    # 34. ABAC 权限策略
    f"""
    CREATE TABLE IF NOT EXISTS access_policy (
        id VARCHAR(64) NOT NULL COMMENT '策略ID',
        resource_scope VARCHAR(255) NOT NULL COMMENT '资源范围',
        subject_condition MEDIUMTEXT NOT NULL COMMENT '主体条件（JSON 字符串）',
        effect VARCHAR(32) NOT NULL COMMENT '效果：ALLOW/DENY',
        priority INT DEFAULT 0 COMMENT '优先级（数字越大越优先）',
        {_META},
        PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='ABAC 权限策略'
    """,

    # 35. 全链审计事件
    f"""
    CREATE TABLE IF NOT EXISTS audit_event (
        id VARCHAR(64) NOT NULL COMMENT '审计事件ID',
        event_type VARCHAR(64) COMMENT '事件类型',
        occurred_at DATETIME COMMENT '发生时间',
        actor VARCHAR(64) COMMENT '操作人',
        actor_role VARCHAR(64) COMMENT '操作人角色',
        action VARCHAR(128) COMMENT '动作',
        target_type VARCHAR(64) COMMENT '目标类型',
        target_id VARCHAR(64) COMMENT '目标ID',
        before_hash VARCHAR(64) COMMENT '变更前哈希',
        after_hash VARCHAR(64) COMMENT '变更后哈希',
        reason TEXT COMMENT '原因',
        trace_id VARCHAR(64) COMMENT '追踪ID',
        metadata MEDIUMTEXT COMMENT '附加元数据（JSON 字符串）',
        signature VARCHAR(128) COMMENT 'HMAC 签名',
        ip_address VARCHAR(64) COMMENT 'IP 地址',
        user_agent VARCHAR(255) COMMENT 'User-Agent',
        resource VARCHAR(64) COMMENT '资源（工作流引擎写入）',
        resource_id VARCHAR(64) COMMENT '资源ID（工作流引擎写入）',
        purpose VARCHAR(255) COMMENT '用途（导出审批等）',
        {_META},
        PRIMARY KEY (id),
        KEY idx_audit_resource (target_type, target_id),
        KEY idx_audit_trace (trace_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='全链审计事件（HMAC 可验证防篡改）'
    """,

    # ============================================================

    # P0-1：策略主数据
    # ============================================================
    f"""
    CREATE TABLE IF NOT EXISTS strategy (
        id VARCHAR(64) NOT NULL COMMENT '策略ID',
        project_version_id VARCHAR(64) NOT NULL COMMENT '关联项目版本ID',
        code VARCHAR(64) NOT NULL COMMENT '策略业务码（项目内唯一）',
        name VARCHAR(128) NOT NULL COMMENT '策略名',
        scope TEXT COMMENT '作用范围（JSON：{{color,classification,responseLevel,domain}}）',
        status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '状态：DRAFT/ACTIVE/RETIRED',
        description TEXT COMMENT '策略说明',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
        PRIMARY KEY (id),
        UNIQUE KEY uk_strategy (project_version_id, code)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='策略（按 project_version 隔离）'
    """,
    f"""
    CREATE TABLE IF NOT EXISTS strategy_version (
        id VARCHAR(64) NOT NULL COMMENT '策略版本ID',
        strategy_id VARCHAR(64) NOT NULL COMMENT '关联策略ID',
        version VARCHAR(64) NOT NULL COMMENT '版本号',
        spec MEDIUMTEXT NOT NULL COMMENT '策略规格（JSON：{{trigger,target_metric,success_criteria,valid_period}}）',
        effective_from DATETIME COMMENT '生效开始时间',
        effective_to DATETIME COMMENT '生效结束时间',
        approval_status VARCHAR(32) DEFAULT 'DRAFT' COMMENT '审批状态：DRAFT/APPROVED/ACTIVE/RETIRED',
        approved_by VARCHAR(64) COMMENT '审批人',
        approved_at DATETIME COMMENT '审批时间',
        change_note TEXT COMMENT '变更说明',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
        PRIMARY KEY (id),
        UNIQUE KEY uk_strategy_ver (strategy_id, version)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='策略版本'
    """,
    f"""
    CREATE TABLE IF NOT EXISTS strategy_action (
        id VARCHAR(64) NOT NULL COMMENT '策略动作ID',
        strategy_version_id VARCHAR(64) NOT NULL COMMENT '关联策略版本ID',
        action_type VARCHAR(32) NOT NULL COMMENT '动作类型：EMAIL/SMS/HOOK/UPDATE_FIELD/CREATE_TASK',
        target VARCHAR(255) COMMENT '接收人/URL/字段名',
        params MEDIUMTEXT COMMENT '动作参数（JSON：{{template,value,condition,...}}）',
        enabled TINYINT(1) DEFAULT 1 COMMENT '是否启用：0否/1是',
        sort_order INT DEFAULT 0 COMMENT '执行顺序',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        PRIMARY KEY (id),
        KEY idx_sa_sv (strategy_version_id, sort_order)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='策略动作'
    """,

    # ============================================================
    # P0-3：审批流模板（多级 stages）
    # ============================================================
    f"""
    CREATE TABLE IF NOT EXISTS workflow_template (
        id VARCHAR(64) NOT NULL COMMENT '审批流模板ID',
        project_id VARCHAR(64) COMMENT '项目ID（NULL=全局默认）',
        code VARCHAR(64) NOT NULL COMMENT '业务码（如 WT_C_DEFAULT）',
        name VARCHAR(128) NOT NULL COMMENT '模板名称',
        flow_type VARCHAR(32) NOT NULL COMMENT '流类型：C/A/B',
        subject_role VARCHAR(64) COMMENT '发起人角色',
        approver_role VARCHAR(64) COMMENT '默认审批人角色',
        cc_roles TEXT COMMENT '抄送角色（JSON 数组）',
        sla_hours INT DEFAULT 48 COMMENT 'SLA 小时数',
        is_default TINYINT(1) DEFAULT 0 COMMENT '是否默认模板：0否/1是',
        description TEXT COMMENT '模板说明',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
        UNIQUE KEY uk_wt (project_id, code),
        PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='审批流模板（按 project_id 隔离）'
    """,
    f"""
    CREATE TABLE IF NOT EXISTS workflow_stage (
        id VARCHAR(64) NOT NULL COMMENT '审批阶段ID',
        template_id VARCHAR(64) NOT NULL COMMENT '关联审批流模板ID',
        stage_order INT NOT NULL COMMENT '阶段顺序（1,2,3...）',
        stage_name VARCHAR(128) NOT NULL COMMENT '阶段名称',
        approver_role VARCHAR(64) NOT NULL COMMENT '审批人角色（如 DISTRICT_MGR）',
        approver_position_type VARCHAR(64) COMMENT '审批人岗位类型',
        sla_hours INT DEFAULT 48 COMMENT '阶段 SLA 小时数',
        allow_auto_approve TINYINT(1) DEFAULT 1 COMMENT '是否允许自动审批：0否/1是',
        condition_expr TEXT COMMENT '跳过条件表达式',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        PRIMARY KEY (id),
        UNIQUE KEY uk_stage (template_id, stage_order)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='审批流阶段（多级 stages）'
    """,

    # ============================================================
    # v1 架构改造 - audit_ai_generation
    # ============================================================
    f"""
    CREATE TABLE IF NOT EXISTS audit_ai_generation (
        id VARCHAR(64) NOT NULL COMMENT 'AI 调用审计ID',
        occurred_at DATETIME COMMENT '发生时间',
        trace_id VARCHAR(64) COMMENT '关联 trace_id',
        agent_id VARCHAR(64) COMMENT '调用方 Agent 名',
        agent_class VARCHAR(64) COMMENT 'Agent 类名',
        skill_id VARCHAR(64) COMMENT '调用方 Skill 名',
        skill_intent VARCHAR(64) COMMENT 'Skill 的 intent',
        model VARCHAR(64) COMMENT 'LLM 模型名',
        prompt_hash VARCHAR(128) COMMENT 'prompt SHA-256（不存原文）',
        prompt_tokens INT DEFAULT 0 COMMENT '输入 token 数',
        completion_tokens INT DEFAULT 0 COMMENT '输出 token 数',
        total_tokens INT DEFAULT 0 COMMENT '总 token 数',
        latency_ms INT DEFAULT 0 COMMENT '调用耗时（毫秒）',
        status VARCHAR(32) DEFAULT 'OK' COMMENT '状态：OK/TIMEOUT/ERROR/RATE_LIMITED/CACHED',
        error_message TEXT COMMENT '错误信息',
        cache_hit TINYINT(1) DEFAULT 0 COMMENT '是否命中缓存：0否/1是',
        request_metadata MEDIUMTEXT COMMENT '附加元数据（JSON 字符串）',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
        PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='LLM 调用审计（复盘/调优/异常追踪）'
    """,
]


# 索引定义（在 init_db 之后执行）
ENTITY_INDEXES: list[str] = [
    "CREATE INDEX IF NOT EXISTS idx_person_code ON person(person_code)",
    "CREATE INDEX IF NOT EXISTS idx_org_parent ON organization(parent_id)",
    "CREATE INDEX IF NOT EXISTS idx_position_assignment_person ON position_assignment(person_id, is_current)",
    "CREATE INDEX IF NOT EXISTS idx_project_version_project ON project_version(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_ingestion_batch_contract ON ingestion_batch(contract_id, period)",
    "CREATE INDEX IF NOT EXISTS idx_metric_snapshot_subject ON metric_snapshot(subject_id, metric_id)",
    "CREATE INDEX IF NOT EXISTS idx_metric_snapshot_run ON metric_snapshot(run_id)",
    "CREATE INDEX IF NOT EXISTS idx_rule_version_ruleset ON rule_version(ruleset_id, version)",
    "CREATE INDEX IF NOT EXISTS idx_rule_execution_run ON rule_execution(run_id)",
    "CREATE INDEX IF NOT EXISTS idx_diagnostic_run_project ON diagnostic_run(project_version_id, period)",
    "CREATE INDEX IF NOT EXISTS idx_diagnostic_signal_run ON diagnostic_signal(run_id, subject_id)",
    "CREATE INDEX IF NOT EXISTS idx_diagnostic_signal_domain ON diagnostic_signal(domain, color)",
    "CREATE INDEX IF NOT EXISTS idx_diagnostic_case_run ON diagnostic_case(run_id)",
    "CREATE INDEX IF NOT EXISTS idx_diagnostic_case_subject ON diagnostic_case(subject_id)",
    "CREATE INDEX IF NOT EXISTS idx_workflow_case ON workflow_instance(case_id)",
    "CREATE INDEX IF NOT EXISTS idx_workflow_state ON workflow_instance(state)",
    "CREATE INDEX IF NOT EXISTS idx_task_assignee ON task(assignee, status)",
    "CREATE INDEX IF NOT EXISTS idx_task_workflow ON task(workflow_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_appeal_case ON appeal(case_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_resource ON audit_event(target_type, target_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_trace ON audit_event(trace_id)",
    "CREATE INDEX IF NOT EXISTS idx_strategy_pv ON strategy(project_version_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_strategy_version_strategy ON strategy_version(strategy_id, version)",
    "CREATE INDEX IF NOT EXISTS idx_strategy_action_sv ON strategy_action(strategy_version_id, sort_order)",
    "CREATE INDEX IF NOT EXISTS idx_rule_set_project ON rule_set(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_rule_version_project ON rule_version(project_id, approval_status)",
    "CREATE INDEX IF NOT EXISTS idx_workflow_template_project ON workflow_template(project_id, flow_type)",
    "CREATE INDEX IF NOT EXISTS idx_workflow_stage_template ON workflow_stage(template_id, stage_order)",
    "CREATE INDEX IF NOT EXISTS idx_audit_ai_trace ON audit_ai_generation(trace_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_ai_agent ON audit_ai_generation(agent_id, occurred_at)",
    "CREATE INDEX IF NOT EXISTS idx_audit_ai_skill ON audit_ai_generation(skill_id, occurred_at)",
    "CREATE INDEX IF NOT EXISTS idx_audit_ai_status ON audit_ai_generation(status, occurred_at)",
]


__all__ = ["ENTITY_SCHEMAS", "ENTITY_INDEXES", "DIALECT"]
