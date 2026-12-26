"""Mock 数据生成器 - 初始化演示数据

按架构师方案 12.1 MVP 必交付第 1 项"指标数据层"要求生成：
- 主数据：组织树（4 层）+ 人员 + 医院 + 品种 + 岗位 + 费用类别
- 数据契约：7 个源系统契约
- 采集批次 + 质量结果
- 指标定义（D1/D2/D4/D5 + D2.ENT 业绩/费用）
- 规则集 + 版本（L1/L2/L3）
- 项目（测试素 + 招待费）+ 版本（10 字段规格）
- 招待费明细（采样到 ~5k 行用于演示，完整 74k 按需扩展）

幂等：可重复执行，已存在的数据跳过。

用法：
    cd backend && python -m data.mock.seed
"""
from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timedelta
from typing import Any

from loguru import logger

from models.database import db_conn, init_db


# ============================================================
# 工具函数
# ============================================================

def _now() -> str:
    return datetime.now().isoformat()


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _execmany(conn, sql: str, rows: list[tuple]):
    """批量插入，跳过唯一约束冲突"""
    try:
        conn.executemany(sql, rows)
    except Exception as e:
        logger.warning(f"批量插入部分失败（忽略）: {e}")


def _exec(conn, sql: str, params: tuple = ()):
    try:
        conn.execute(sql, params)
    except Exception as e:
        logger.debug(f"SQL 执行跳过: {e}")


# ============================================================
# 主数据生成
# ============================================================

def seed_master_data(conn):
    """生成主数据：组织 / 人员 / 医院 / 品种 / 岗位 / 费用类别"""
    logger.info("生成主数据...")

    # 大区 → 区域 → 地区 三层（招待费试点需要 ~25 区域 / 180 地区）
    big_regions = [
        ("BR_EAST", "华东大区", "消化"),
        ("BR_SOUTH", "华南大区", "消化"),
        ("BR_NORTH", "华北大区", "心脑"),
        ("BR_WEST", "西部大区", "心脑"),
    ]
    region_per_br = 6  # 4 * 6 = 24 区域（接近 25）
    district_per_region = 8  # 24 * 8 = 192 地区（接近 180）

    # 岗位字典
    positions = [
        ("POS_REP", "医药代表", "REP"),
        ("POS_REP_YK", "医药代表-YK", "REP"),
        ("POS_DIST_MGR", "地区经理", "MGR"),
        ("POS_REG_MGR", "区域经理", "MGR"),
        ("POS_BR_MGR", "大区经理", "MGR"),
    ]
    _execmany(conn, """
        INSERT OR IGNORE INTO position_dict (id, code, name, role_level)
        VALUES (?, ?, ?, ?)
    """, [(_id("pos"), code, name, level) for code, name, level in positions])

    # 品种
    products = [
        ("P_XINSI", "XINSI", "测试素", "心脑", "growth"),
        ("P_DIGEST_A", "DIG_A", "消化品种A", "消化", "mature"),
        ("P_DIGEST_B", "DIG_B", "消化品种B", "消化", "mature"),
        ("P_HEART_A", "HRT_A", "心脑品种A", "心脑", "growth"),
    ]
    _execmany(conn, """
        INSERT OR IGNORE INTO product (id, product_code, name, business_line, lifecycle_stage)
        VALUES (?, ?, ?, ?, ?)
    """, products)

    # 费用类别
    _execmany(conn, """
        INSERT OR IGNORE INTO fee_category (id, code, name, parent_id)
        VALUES (?, ?, ?, ?)
    """, [
        (_id("fee"), "ENT", "招待费", None),
        (_id("fee"), "DEV", "开发费", None),
        (_id("fee"), "TRAVEL", "差旅费", None),
    ])

    # 组织树 + 人员（招待费试点 2470 代表 / 测试素 1100 代表）
    region_count = 0
    district_count = 0
    rep_count = 0

    # 先收集所有组织的 ID（用于后续绑定 manager）
    big_region_ids: list[tuple[str, str, str]] = []  # (br_id, br_name, br_line)
    region_ids: list[tuple[str, str, str, str]] = []  # (r_id, r_name, br_id, br_line)
    district_ids: list[tuple[str, str, str, str, str]] = []  # (d_id, d_name, r_id, br_line, d_code)

    for br_code, br_name, br_line in big_regions:
        br_id = _id("org")
        _exec(conn, """
            INSERT OR IGNORE INTO organization (id, org_code, name, org_level, parent_id, business_line, status)
            VALUES (?, ?, ?, 'BIG_REGION', NULL, ?, 'ACTIVE')
        """, (br_id, br_code, br_name, br_line))
        big_region_ids.append((br_id, br_name, br_line))

        for r_idx in range(region_per_br):
            region_count += 1
            r_code = f"R_{br_code}_{r_idx+1:02d}"
            r_name = f"{br_name}-区域{r_idx+1}"
            r_id = _id("org")
            _exec(conn, """
                INSERT OR IGNORE INTO organization (id, org_code, name, org_level, parent_id, business_line, status)
                VALUES (?, ?, ?, 'REGION', ?, ?, 'ACTIVE')
            """, (r_id, r_code, r_name, br_id, br_line))
            region_ids.append((r_id, r_name, br_id, br_line))

            for d_idx in range(district_per_region):
                district_count += 1
                d_code = f"D_{r_code}_{d_idx+1:02d}"
                d_name = f"{r_name}-地区{d_idx+1}"
                d_id = _id("org")
                _exec(conn, """
                    INSERT OR IGNORE INTO organization (id, org_code, name, org_level, parent_id, business_line, status)
                    VALUES (?, ?, ?, 'DISTRICT', ?, ?, 'ACTIVE')
                """, (d_id, d_code, d_name, r_id, br_line))
                district_ids.append((d_id, d_name, r_id, br_line, d_code))

    # ====== 管理层人员生成（C1 阶段 2026-07-25 招待费聚焦）======
    # 为每个大区/区域/地区生成 1 名对应层级的经理，绑定到该组织
    # 之前只有医药代表，approver_resolver 找不到管理者会降级到 ADMIN
    mgr_count = 0
    seq = 0

    def _add_manager(name: str, position_type: str, org_id: str, business_line: str, person_code: str):
        """插入一名经理到 person + position_assignment"""
        nonlocal seq
        seq += 1
        pid = _id("p")
        _exec(conn, """
            INSERT OR IGNORE INTO person (id, person_code, name, employee_id, position_type, business_line, status, joined_at)
            VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?)
        """, (pid, person_code, name, f"M{seq:05d}", position_type, business_line, _now()))
        _exec(conn, """
            INSERT OR IGNORE INTO position_assignment (id, person_id, org_id, position_code, hospital_ids, product_ids, valid_from, valid_to, is_current)
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1)
        """, (_id("pa"), pid, org_id, position_type, "[]", "[]", _now()))
        return pid

    # 1) 大区经理：每个大区 1 名
    for br_id, br_name, br_line in big_region_ids:
        for k in range(1, 3):  # 每大区 2 名大区经理（避免单人审批单点）
            _add_manager(
                name=f"{br_name}-大区经理{k}",
                position_type="大区经理",
                org_id=br_id,
                business_line=br_line,
                person_code=f"MGR_BR_{br_id[-6:]}_{k}",
            )
            mgr_count += 1

    # 2) 区域经理：每个区域 1 名
    for r_id, r_name, _br_id, br_line in region_ids:
        _add_manager(
            name=f"{r_name}-区域经理",
            position_type="区域经理",
            org_id=r_id,
            business_line=br_line,
            person_code=f"MGR_RG_{r_id[-6:]}_1",
        )
        mgr_count += 1

    # 3) 地区经理：每个地区 1 名
    for d_id, d_name, _r_id, br_line, _d_code in district_ids:
        _add_manager(
            name=f"{d_name}-地区经理",
            position_type="地区经理",
            org_id=d_id,
            business_line=br_line,
            person_code=f"MGR_DT_{d_id[-6:]}_1",
        )
        mgr_count += 1

    logger.info(f"管理层人员: {mgr_count} 名（大区/区域/地区经理）")

    # 代表人员（每个地区 8-12 个代表）
    for d_id, d_name, _r_id, br_line, d_code in district_ids:
        reps_per_district = 12 if br_line == "消化" else 8
        for rep_idx in range(reps_per_district):
            rep_count += 1
            person_id = _id("p")
            person_code = f"P{rep_count:05d}"
            is_yk = 1 if rep_idx % 3 == 0 else 0
            position_code = "医药代表-YK" if is_yk else "医药代表"
            _exec(conn, """
                INSERT OR IGNORE INTO person (id, person_code, name, employee_id, position_type, business_line, status, joined_at)
                VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?)
            """, (person_id, person_code, f"代表{rep_count:05d}", f"E{rep_count:05d}",
                  position_code, br_line, _now()))

            # 定岗（SCD2）
            _exec(conn, """
                INSERT OR IGNORE INTO position_assignment (id, person_id, org_id, position_code, hospital_ids, product_ids, valid_from, valid_to, is_current)
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1)
            """, (_id("pa"), person_id, d_id, position_code, "[]", "[]", _now()))

    logger.info(f"组织树: 4 大区 / {region_count} 区域 / {district_count} 地区 / {rep_count} 代表 / {mgr_count} 经理")

    # 医院（每地区 5 家，其中 1 家标杆）
    hospital_count = 0
    for d_idx in range(district_count):
        for h_idx in range(5):
            hospital_count += 1
            h_id = _id("h")
            h_code = f"H{hospital_count:05d}"
            is_benchmark = 1 if h_idx == 0 else 0
            _exec(conn, """
                INSERT OR IGNORE INTO hospital (id, hospital_code, name, province, city, tier, is_benchmark, market_maturity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (h_id, h_code, f"医院{hospital_count:05d}", "广东", "深圳",
                  "三甲" if is_benchmark else "二甲", is_benchmark,
                  random.choice(["mature", "growth", "emerging"])))

    logger.info(f"医院: {hospital_count} 家")


# ============================================================
# 测试素多层级诊断对象
# ============================================================

def _seed_xinsi_subjects(conn, org_snapshot_id: str = "SNAP_XINSI_202607"):
    """测试素多层级诊断对象（subject 表）
    - 2 大区 × 3 地区 × 30 代表 = 180 PERSON
    - 6 DISTRICT
    - 2 REGION
    - 6 HOSPITAL（每地区 1 家标杆，2 大区各 3 家）

    修复：原 seed 未写 subject 表 → orchestrator._query_subjects 返回空 → 拆批空 → 4 层级全跑不出
    """
    logger.info("生成测试素多层级诊断对象...")

    # 1) 查询已有组织（4 大区 + 24 区域 + 192 地区已 seed）
    # 选 P_XINSI 业务线（心脑）的 2 大区 / 6 区域 / 6 地区
    cur = conn.execute("""
        SELECT br.id AS br_id, br.org_code AS br_code, br.name AS br_name
        FROM organization br
        WHERE br.org_level = 'BIG_REGION' AND br.business_line = '心脑'
        ORDER BY br.org_code LIMIT 2
    """)
    big_regions = [dict(r) for r in cur.fetchall()]
    if len(big_regions) < 2:
        logger.warning("心脑大区不足 2 个，跳过测试素 subject seed")
        return

    # 为每个大区选 3 个区域（子集）
    region_ids = []
    district_ids_by_region: dict[str, list[str]] = {}
    for br in big_regions:
        cur = conn.execute("""
            SELECT id, org_code, name FROM organization
            WHERE org_level = 'REGION' AND parent_id = ?
            ORDER BY org_code LIMIT 3
        """, (br["br_id"],))
        regions = [dict(r) for r in cur.fetchall()]
        for r in regions:
            region_ids.append(r["id"])
            # 每个区域选 1 个地区（确保 district 数量 = 2 * 3 = 6）
            cur2 = conn.execute("""
                SELECT id, org_code, name FROM organization
                WHERE org_level = 'DISTRICT' AND parent_id = ?
                ORDER BY org_code LIMIT 1
            """, (r["id"],))
            districts = [dict(r) for r in cur2.fetchall()]
            district_ids_by_region[r["id"]] = [d["id"] for d in districts]

    district_ids = [d for ds in district_ids_by_region.values() for d in ds]
    if len(district_ids) != 6:
        logger.warning(f"心脑地区不足 6 个（实际 {len(district_ids)}），跳过测试素 subject seed")
        return

    # 2) 查询标杆医院（每地区 1 家）
    hospital_ids_by_district: dict[str, list[str]] = {}
    benchmark_hospitals: list[tuple[str, str]] = []  # (hosp_id, district_id)
    cur = conn.execute("""
        SELECT id, hospital_code, name FROM hospital
        WHERE is_benchmark = 1
        ORDER BY hospital_code LIMIT 6
    """)
    bm_list = [dict(r) for r in cur.fetchall()]
    if len(bm_list) < 6:
        logger.warning(f"标杆医院不足 6 家（实际 {len(bm_list)}）")
    # 平局分配 6 家标杆医院到 6 个地区
    for i, d_id in enumerate(district_ids):
        if i < len(bm_list):
            h = bm_list[i]
            hospital_ids_by_district[d_id] = [h["id"]]
            benchmark_hospitals.append((h["id"], d_id))

    # 3) 构建 subject 行
    rows = []
    now = _now()
    # REGION 主体
    for rid in region_ids:
        rows.append((f"SUBJ_XINSI_REGION_{rid[-8:]}", "REGION", rid, org_snapshot_id,
                     None, rid, None, "P_XINSI", now, now))
    # DISTRICT 主体
    for did in district_ids:
        rows.append((f"SUBJ_XINSI_DIST_{did[-8:]}", "DISTRICT", did, org_snapshot_id,
                     None, did, None, "P_XINSI", now, now))
    # HOSPITAL 主体（每地区 1 家标杆）
    for h_id, d_id in benchmark_hospitals:
        rows.append((f"SUBJ_XINSI_HOSP_{h_id[-8:]}", "HOSPITAL", h_id, org_snapshot_id,
                     None, d_id, h_id, "P_XINSI", now, now))
    # PERSON 主体（每地区 30 代表）
    for did in district_ids:
        for i in range(30):
            sid = f"SUBJ_XINSI_REP_{did[-5:]}_{i+1:03d}"
            rows.append((sid, "PERSON", sid, org_snapshot_id,
                         None, did, None, "P_XINSI", now, now))

    _execmany(conn, """
        INSERT OR IGNORE INTO subject
        (id, subject_type, master_id, org_snapshot_id, person_id, org_id,
         hospital_id, product_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rows)

    logger.info(
        f"测试素多层级 subject 已 seed: "
        f"REGION={len(region_ids)} / DISTRICT={len(district_ids)} / "
        f"HOSPITAL={len(benchmark_hospitals)} / PERSON={30 * len(district_ids)} "
        f"= 总 {len(rows)} 行"
    )


# ============================================================
# 数据契约 + 采集批次
# ============================================================

def seed_data_contracts(conn):
    """7 个源系统契约（架构师 5.1）"""
    logger.info("生成数据契约与采集批次...")
    contracts = [
        ("C_CLOUD", "cloud_platform", "1.0.0", "数据管理部", "P0", "PUBLIC"),
        ("C_FIN", "finance_payment", "1.0.0", "财务部", "P0", "CONFIDENTIAL"),
        ("C_CRM", "crm", "1.0.0", "销售运营", "P1", "INTERNAL"),
        ("C_SFE", "sfe", "1.0.0", "SFE 团队", "P1", "INTERNAL"),
        ("C_AI_INSP", "ai_inspection", "1.0.0", "AI 查房", "P2", "INTERNAL"),
        ("C_HR", "hr", "1.0.0", "HR", "P1", "CONFIDENTIAL"),
        ("C_POS", "position_assignment", "1.0.0", "HR", "P1", "INTERNAL"),
    ]
    for cid, source, ver, owner, sla, sens in contracts:
        _exec(conn, """
            INSERT OR IGNORE INTO data_contract (id, source, schema_version, owner, sla, sensitivity, schema_definition)
            VALUES (?, ?, ?, ?, ?, ?, '{}')
        """, (cid, source, ver, owner, sla, sens))

        # 每个契约生成 5 个月采集批次（2026-01 ~ 2026-05）
        for month in range(1, 6):
            period = f"2026-{month:02d}"
            batch_id = _id("batch")
            _exec(conn, """
                INSERT OR IGNORE INTO ingestion_batch (id, contract_id, period, checksum, row_count, status, ingested_at)
                VALUES (?, ?, ?, ?, ?, 'COMPLETED', ?)
            """, (batch_id, cid, period, f"sha256_{batch_id[:8]}",
                  random.randint(1000, 75000), _now()))

            # 质量结果
            _exec(conn, """
                INSERT OR IGNORE INTO data_quality_result (id, batch_id, rule_id, score, issue_count, decision, details)
                VALUES (?, ?, ?, ?, ?, ?, '{}')
            """, (_id("dq"), batch_id, f"DQ_{cid}", random.uniform(0.85, 1.0),
                  random.randint(0, 50), "PASS"))


# ============================================================
# 指标定义
# ============================================================

def seed_metrics(conn):
    """指标定义（D2.ENT 招待费专用）"""
    logger.info("生成指标定义（D2.ENT only）...")
    metrics = [
        # D2 费用健康度（招待费）
        ("M_D2_RATE", "D2_RATE", "费率", "D2", "fee / revenue", "PERSON_MONTH", "%", "费用组", "1.0.0", "Y/X=费用/收入"),
        ("M_D2_ENT_PERF", "D2_ENT_PERF", "招待费业绩得分", "D2.ENT", "perf_score_v4_16", "PERSON_MONTH", "score", "费用组", "4.16.0", "业绩得分 0-55"),
        ("M_D2_ENT_FEE", "D2_ENT_FEE", "招待费费用得分", "D2.ENT", "fee_score_v4_17", "PERSON_MONTH", "score", "费用组", "4.17.0", "费用得分 0-45"),
        ("M_D2_ENT_TOTAL", "D2_ENT_TOTAL", "招待费综合得分", "D2.ENT", "perf + fee", "PERSON_MONTH", "score", "费用组", "4.20.0", "综合 0-100"),
    ]
    _execmany(conn, """
        INSERT OR IGNORE INTO metric_definition (id, metric_code, name, domain, expression, grain, unit, owner, version, description)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, metrics)


# ============================================================
# 规则集与版本
# ============================================================

def seed_rules(conn):
    """规则集 + 版本（招待费聚焦版：D2.ENT + 通用 L1/L2）

    B1/B2 阶段（2026-07-25）：
    - 规则定义从 rules/ 目录的 YAML 文件迁移到 data.mock.rule_definitions.RULE_DEFINITIONS
    - DSL 仍为 YAML 字符串，写入 rule_version.dsl 字段
    - 治理中心 UI 可基于相同 DSL 直接编辑/发布新版本

    P0-2 多项目支撑（2026-07-25）：
    - rule_set.project_id：NULL=全局共享，非NULL=项目独占
    - rule_version.project_id：同上
    """
    logger.info("生成规则集与版本（D2.ENT + L1/L2，含 project_id 绑定）...")

    # 延迟导入避免循环依赖
    from data.mock.rule_definitions import (
        RULE_DEFINITIONS,
        RULE_SETS,
        RULE_VERSION_METADATA,
        RULE_PROJECT_BINDINGS,
    )

    # 1. 规则集（含 project_id）
    _execmany(conn, """
        INSERT OR IGNORE INTO rule_set
        (id, code, name, domain, layer, description, project_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, RULE_SETS)

    # 1.1 更新已存在 rule_set 的 project_id（兼容旧 seed）
    for row in RULE_SETS:
        rs_id, _code, _name, _domain, _layer, _desc, project_id = row
        if project_id:
            _exec(conn,
                  "UPDATE rule_set SET project_id = ? WHERE id = ? AND project_id IS NULL",
                  (project_id, rs_id))

    # 2. 规则版本（含 DSL + project_id）
    rule_versions = []
    for rv_id, rs_id, ver, layer, status, approver, eff_from, note, project_id in RULE_VERSION_METADATA:
        dsl_text = RULE_DEFINITIONS.get(rv_id, "")
        if not dsl_text:
            logger.warning(f"  规则 {rv_id} 未在 RULE_DEFINITIONS 中找到 DSL，跳过")
            continue
        rule_versions.append((
            rv_id, rs_id, ver, dsl_text, eff_from, None,
            status, approver, _now(), note, project_id,
        ))
        logger.info(
            f"  规则 {rv_id} (project={project_id or 'GLOBAL'}) DSL 长度 {len(dsl_text)} 字符"
        )

    _execmany(conn, """
        INSERT OR IGNORE INTO rule_version
        (id, ruleset_id, version, dsl, effective_from, effective_to,
         approval_status, approved_by, approved_at, change_note, project_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rule_versions)

    # 2.1 更新已存在 rule_version 的 project_id（兼容旧 seed）
    for rv_id, _, _, _, _, _, _, _, project_id in RULE_VERSION_METADATA:
        if project_id:
            _exec(conn,
                  "UPDATE rule_version SET project_id = ? WHERE id = ? AND project_id IS NULL",
                  (project_id, rv_id))

    logger.info(f"  规则项目绑定: {RULE_PROJECT_BINDINGS}")


# ============================================================
# 项目与版本
# ============================================================


def seed_workflow_templates(conn):
    """审批流模板（P0-3 多项目支撑 2026-07-25）

    生成：
    - 全局默认 3 个模板（C/A/B）
    - 招待费项目级默认 C 流模板（覆盖全局）
    """
    logger.info("生成审批流模板（全局默认 + 招待费项目默认）...")
    from services import workflow_template_service

    # 1. 全局默认 C 流：医药代表 → 地区经理
    try:
        wt_c = workflow_template_service.get_template_by_code(
            code="WT_GLOBAL_C_DEFAULT", project_id=None
        )
    except Exception:
        wt_c = None
    if not wt_c:
        template_id = workflow_template_service.create_template(
            code="WT_GLOBAL_C_DEFAULT",
            name="全局默认 C 流（代表 → 地区经理）",
            flow_type="C",
            project_id=None,
            subject_role="REP",
            approver_role="DISTRICT_MGR",
            cc_roles=["ADMIN_DEPT"],
            sla_hours=48,
            is_default=True,
            description="C 流默认模板：医药代表提交改进计划，地区经理审批",
        )
        workflow_template_service.add_stage(
            template_id=template_id,
            stage_order=1,
            stage_name="地区经理审批",
            approver_role="DISTRICT_MGR",
            approver_position_type="地区经理",
            sla_hours=48,
            allow_auto_approve=True,
        )
        logger.info(f"  创建全局默认 C 流模板: {template_id}")

    # 2. 全局默认 A 流：地区经理 → 区域经理
    try:
        wt_a = workflow_template_service.get_template_by_code(
            code="WT_GLOBAL_A_DEFAULT", project_id=None
        )
    except Exception:
        wt_a = None
    if not wt_a:
        template_id = workflow_template_service.create_template(
            code="WT_GLOBAL_A_DEFAULT",
            name="全局默认 A 流（地区 → 区域）",
            flow_type="A",
            project_id=None,
            subject_role="DISTRICT_MGR",
            approver_role="REGION_MGR",
            cc_roles=["ADMIN_DEPT"],
            sla_hours=48,
            is_default=True,
            description="A 流默认模板：地区经理提交，区域经理审批",
        )
        workflow_template_service.add_stage(
            template_id=template_id,
            stage_order=1,
            stage_name="区域经理审批",
            approver_role="REGION_MGR",
            approver_position_type="区域经理",
            sla_hours=48,
            allow_auto_approve=True,
        )
        logger.info(f"  创建全局默认 A 流模板: {template_id}")

    # 3. 全局默认 B 流：区域经理 → 大区经理
    try:
        wt_b = workflow_template_service.get_template_by_code(
            code="WT_GLOBAL_B_DEFAULT", project_id=None
        )
    except Exception:
        wt_b = None
    if not wt_b:
        template_id = workflow_template_service.create_template(
            code="WT_GLOBAL_B_DEFAULT",
            name="全局默认 B 流（区域 → 大区）",
            flow_type="B",
            project_id=None,
            subject_role="REGION_MGR",
            approver_role="BIG_REGION_MGR",
            cc_roles=["ADMIN_DEPT"],
            sla_hours=48,
            is_default=True,
            description="B 流默认模板：区域经理提交，大区经理审批",
        )
        workflow_template_service.add_stage(
            template_id=template_id,
            stage_order=1,
            stage_name="大区经理审批",
            approver_role="BIG_REGION_MGR",
            approver_position_type="大区经理",
            sla_hours=48,
            allow_auto_approve=True,
        )
        logger.info(f"  创建全局默认 B 流模板: {template_id}")


def seed_strategies(conn):
    """策略种子数据（P0-1 多项目支撑 2026-07-25）

    为招待费项目（P_ENT）生成 3 个示例策略：
    - STRAT_ENT_REDUCE_RATIO：双红高风险自动触发降低费比
    - STRAT_ENT_INTERVIEW：双黄关注类触发辅导访谈
    - STRAT_ENT_WATCH：单黄观察类触发关注名单
    """
    logger.info("生成策略种子数据（招待费项目 P_ENT）...")
    from services import strategy_engine

    # 找招待费项目的 project_version_id
    with db_conn() as conn2:
        cur = conn2.execute(
            "SELECT id FROM project_version WHERE project_id = ? LIMIT 1",
            ("P_ENT",),
        )
        row = cur.fetchone()
        if not row:
            logger.warning("  未找到 P_ENT 项目版本，跳过策略 seed")
            return
        pv_id = row["id"]

    # 1. 风险类策略（双红/风险 → 强制反馈 + 立即计划）
    try:
        existing = next(
            (s for s in strategy_engine.list_strategies(project_version_id=pv_id)
             if s["code"] == "STRAT_ENT_REDUCE_RATIO"),
            None,
        )
    except Exception:
        existing = None

    if not existing:
        sid = strategy_engine.create_strategy(
            project_version_id=pv_id,
            code="STRAT_ENT_REDUCE_RATIO",
            name="降低费比（双红高风险）",
            scope={
                "color": ["RED", "BLACK"],
                "classification": ["RISK", "SEVERE_FEE_ANOMALY", "HARD_SIGNAL_TRIGGERED"],
                "responseLevel": ["P0", "P1"],
                "domain": ["D2.ENT"],
            },
            description="业绩+费用双红，强制反馈并启动降低费比改进计划",
        )
        # 添加版本
        v1 = strategy_engine.create_strategy_version(
            strategy_id=sid,
            version="1.0.0",
            spec={
                "trigger": "perfGroup == 'RED' and feeGroup == 'RED'",
                "target_metric": "fee_ratio",
                "success_criteria": "fee_ratio < 0.025 within 30d",
                "valid_period": "30d",
            },
            change_note="初始版本",
        )
        # 添加动作
        strategy_engine.add_action(
            strategy_version_id=v1,
            action_type="CREATE_TASK",
            target="地区经理",
            params={
                "task_action": "FORCE_FEEDBACK_IMMEDIATE_PLAN",
                "due_hours": 24,
            },
            sort_order=1,
        )
        strategy_engine.add_action(
            strategy_version_id=v1,
            action_type="EMAIL",
            target="region_mgr@company.com",
            params={
                "template": "risk_alert",
                "subject": "【高风险】代表 {person_name} 双红预警",
            },
            sort_order=2,
        )
        # 发布
        strategy_engine.publish_version(v1, approver="admin")
        logger.info(f"  创建策略 STRAT_ENT_REDUCE_RATIO: {sid}")

    # 2. 关注类策略（双黄 → 关注辅导）
    if not next(
        (s for s in strategy_engine.list_strategies(project_version_id=pv_id)
         if s["code"] == "STRAT_ENT_INTERVIEW"),
        None,
    ):
        sid = strategy_engine.create_strategy(
            project_version_id=pv_id,
            code="STRAT_ENT_INTERVIEW",
            name="辅导访谈（关注类）",
            scope={
                "color": ["YELLOW"],
                "classification": ["CONCERN", "ELEVATED_FEE_RATE"],
                "responseLevel": ["P2"],
                "domain": ["D2.ENT"],
            },
            description="双黄/黄绿组合，启动辅导访谈",
        )
        v1 = strategy_engine.create_strategy_version(
            strategy_id=sid,
            version="1.0.0",
            spec={
                "trigger": "(perfGroup == 'YELLOW' and feeGroup == 'YELLOW')",
                "target_metric": "fee_ratio",
                "success_criteria": "fee_ratio trend down 5% within 30d",
                "valid_period": "30d",
            },
            change_note="初始版本",
        )
        strategy_engine.add_action(
            strategy_version_id=v1,
            action_type="CREATE_TASK",
            target="地区经理",
            params={
                "task_action": "FORCE_FEEDBACK",
                "due_hours": 72,
            },
            sort_order=1,
        )
        strategy_engine.publish_version(v1, approver="admin")
        logger.info(f"  创建策略 STRAT_ENT_INTERVIEW: {sid}")


def seed_projects(conn):
    """1 个首诊项目 + 版本（D2.ENT 招待费聚焦）"""
    logger.info("生成项目与版本（D2.ENT only）...")

    # 项目 1：招待费快速扫描 v4.20
    _exec(conn, """
        INSERT OR IGNORE INTO diagnostic_project (id, code, name, owner, project_type, domain_scope, lifecycle, status, description)
        VALUES (?, 'ENT_V4_20', '招待费快速扫描 v4.20', '经营管理部', 'ENTERTAINMENT', 'D2.ENT', 'mature', 'ACTIVE',
                '医药代表层级招待费全员评分+风险/关注分类+申诉反馈+月度循证')
    """, ("P_ENT",))

    ent_spec = {
        "1.项目名称": "招待费快速扫描 v4.20",
        "2.核心诊断问题": "医药代表层级招待费使用效率，AI 月度扫描+分类+申诉+反馈+追踪",
        "3.诊断对象": "视角：人×费用；层级：代表层（全员 2470 人）",
        "4.诊断指标": "P=月均招待费 / Q=费用结构与费率 / R=人数覆盖 / E=费效比",
        "5.判定与响应": "全员评分（业绩55+费用45=100）；v4.18 仅输出🔴风险+⚠️关注两类",
        "6.多域关联": "收入×费用交叉；费率异常→收入→业务行为根因",
        "7.数据质量": "完整度≥60%方诊断；<60%标注数据断点",
        "8.因果定位": "结果圈（费用健康度）；前置预警+根因回溯",
        "9.诊断周期": "月度循环（每月12日诊断日）",
        "10.生命周期": "成熟期（阈值标准：业绩55%+费效45%）",
    }
    _exec(conn, """
        INSERT OR IGNORE INTO project_version (id, project_id, version, ten_field_spec, effective_from, effective_to, approval_status, approved_by, approved_at, status)
        VALUES (?, ?, '4.20.0', ?, '2026-07-01', NULL, 'APPROVED', 'admin', ?, 'ACTIVE')
    """, ("PV_ENT_420", "P_ENT", json.dumps(ent_spec, ensure_ascii=False), _now()))


# ============================================================
# 招待费明细采样数据（用于规则执行演示）
# ============================================================

def seed_entertainment_sample(conn, sample_size: int = 5000):
    """生成招待费明细采样数据（完整 74k 按需扩展）

    存储为 metric_snapshot 的形式（域=D2.ENT），用于规则执行演示
    """
    logger.info(f"生成招待费采样数据 (~{sample_size} 条)...")

    # 查询所有代表
    cur = conn.execute("""
        SELECT p.id, p.business_line FROM person p
        WHERE p.position_type IN ('医药代表', '医药代表-YK') AND p.status='ACTIVE'
        LIMIT ?
    """, (sample_size,))
    persons = cur.fetchall()
    if not persons:
        logger.warning("无代表数据，跳过招待费采样")
        return

    # 为每个代表生成月度业绩/费用指标快照（2026-01 ~ 2026-05）
    snapshots = []
    for p in persons:
        person_id = p["id"]
        business_line = p["business_line"]
        for month in range(1, 6):
            period = f"2026-{month:02d}"
            # 模拟业绩组（GREEN/YELLOW/RED）
            perf_group = random.choices(["GREEN", "YELLOW", "RED"], weights=[50, 35, 15])[0]
            # 模拟费用组
            fee_group = random.choices(["GREEN", "YELLOW", "RED"], weights=[55, 30, 15])[0]
            # 业绩百分位（0-1）
            perf_percentile = random.uniform(0, 1)
            # 费率
            fee_rate = random.uniform(0.005, 0.05)
            # 月均招待费（元）
            fee_amount = random.uniform(500, 15000)
            # 业绩得分（0-55）
            perf_score = random.uniform(0, 55)
            # 费用得分（0-45）
            fee_score = random.uniform(0, 45)

            # 写入 5 个指标快照
            for metric_code, value in [
                ("D2_ENT_PERF", perf_score),
                ("D2_ENT_FEE", fee_score),
                ("D2_ENT_TOTAL", perf_score + fee_score),
                ("D2_RATE", fee_rate),
                ("D1_S1", random.uniform(0.4, 1.2)),  # 业绩进度
            ]:
                snap_id = _id("ms")
                metric_id = f"M_{metric_code}"
                snapshots.append((
                    snap_id, None, person_id, metric_id, period, value,
                    json.dumps({"perf_group": perf_group, "fee_group": fee_group,
                                "perf_percentile": perf_percentile,
                                "fee_amount": fee_amount,
                                "business_line": business_line}),
                    None, "1.0.0", None, "MONTH"
                ))

    _execmany(conn, """
        INSERT OR IGNORE INTO metric_snapshot
        (id, run_id, subject_id, metric_id, period, value, lineage, source_batch_id, formula_version, org_snapshot_id, time_grain)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, snapshots)
    logger.info(f"招待费采样完成: {len(snapshots)} 条指标快照（{len(persons)} 代表 × 5 月 × 5 指标）")


# ============================================================
# 知识项示例
# ============================================================

def seed_diagnostic_cases(conn):
    """生成诊断运行 + 诊断卡 + 信号 + 工作流实例 demo 数据

    覆盖 4 种灯色（GREEN/YELLOW/RED/BLACK）+ 多个状态，使 Dashboard / Cases / Workflows 页面有数据可显示。
    M4 v2.0：增加华东大区试点 scope_id + 人工对照 manual_color（75% 一致率）。
    幂等：以固定 ID 写入，重复执行不会重复插入。
    """
    logger.info("生成诊断运行/诊断卡/工作流实例 demo 数据...")

    # 取已存在的 project_version（仅 D2.ENT 招待费）
    pv_ent = conn.execute(
        "SELECT id FROM project_version WHERE id = ?", ("PV_ENT_420",)
    ).fetchone()
    if not pv_ent:
        logger.warning("招待费项目版本未找到，跳过诊断卡生成")
        return

    # 取若干人员作为诊断对象（subject_id）
    person_rows = conn.execute(
        "SELECT id, person_code, name FROM person LIMIT 12"
    ).fetchall()
    if not person_rows:
        logger.warning("人员数据未找到，跳过诊断卡生成")
        return
    persons = [dict(r) for r in person_rows]

    now = _now()
    period = "2026-07"
    # M4 试点范围：华东大区
    pilot_scope_id = "REGION_HUADONG"

    # 2 个诊断运行（标记 scope_id 为华东试点）
    runs = [
        ("RUN_XINSI_202607", "PV_XINSI_1", period, pilot_scope_id, "COMPLETED", 100, now, now),
        ("RUN_ENT_202607", "PV_ENT_420", period, pilot_scope_id, "COMPLETED", 100, now, now),
    ]
    _execmany(conn, """
        INSERT OR IGNORE INTO diagnostic_run
        (id, project_version_id, period, scope_id, status, progress, started_at, completed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, runs)

    # 12 个诊断卡（每个 run 6 个，覆盖 4 种灯色）
    colors_cycle = ["GREEN", "YELLOW", "RED", "BLACK"]
    statuses_cycle = ["PUBLISHED", "FEEDBACK_PENDING", "PLAN_PENDING", "APPROVAL_PENDING",
                      "IN_PROGRESS", "CLOSED"]
    # M4 双轨：人工对照灯色映射（9/12=75% 一致率，符合 v2.0 目标 70-80%）
    # i=4: 系统GREEN→人工YELLOW（轻度低估）
    # i=8: 系统YELLOW→人工RED（人工更严）
    # i=11: 系统BLACK→人工RED（人工认为未达黑灯）
    manual_color_map = {
        4: "YELLOW",
        8: "RED",
        11: "RED",
    }
    cases_data = []
    signals_data = []
    workflows_data = []
    manual_updates = []  # (case_id, manual_color, manual_decided_by, manual_note)

    for i in range(12):
        run_id = "RUN_XINSI_202607" if i < 6 else "RUN_ENT_202607"
        person = persons[i % len(persons)]
        case_id = f"CASE_{run_id}_{i+1:02d}"
        color = colors_cycle[i % 4]
        status = statuses_cycle[i % 6]
        case_code = f"{person['person_code']}-{period}-{color[0]}"

        cases_data.append((
            case_id, run_id, person["id"], case_code,
            "personal_card_v2", status, now if status == "PUBLISHED" else None,
        ))

        # 每个诊断卡 1-2 个信号（不同域）
        domains = ["D1", "D2"] if i < 6 else ["D2.ENT", "D4"]
        for d_idx, domain in enumerate(domains):
            sig_id = f"SIG_{case_id}_{d_idx+1}"
            response_level = "P0" if color == "BLACK" else "P1" if color == "RED" else "P2"
            signals_data.append((
                sig_id, run_id, person["id"], domain,
                "PERSON", color, color, "RISK" if color in ("RED", "BLACK") else "WATCH",
                response_level, None, None, "{}",
            ))

        # 每个诊断卡 1 个工作流实例
        wf_id = f"WF_{case_id}"
        # SLA 截止：黑灯 48h / 红灯 7 天 / 黄灯 14 天 / 绿灯 30 天
        sla_days = 2 if color == "BLACK" else 7 if color == "RED" else 14 if color == "YELLOW" else 30
        sla_deadline = (datetime.now() + timedelta(days=sla_days)).isoformat()
        wf_state = {
            "PUBLISHED": "FEEDBACK_PENDING",
            "FEEDBACK_PENDING": "PLAN_PENDING",
            "PLAN_PENDING": "APPROVAL_PENDING",
            "APPROVAL_PENDING": "IN_PROGRESS",
            "IN_PROGRESS": "REVIEW_PENDING",
            "CLOSED": "CLOSED",
        }.get(status, "DRAFT")
        workflows_data.append((
            wf_id, case_id, "v1.0.0", wf_state, "C", sla_deadline, 0,
        ))

        # M4 人工对照标注（所有 case 都有 manual_color，i 在 manual_color_map 中的为不一致）
        manual_color = manual_color_map.get(i, color)
        is_agree = manual_color == color
        note = "专家签字一致" if is_agree else f"专家判定为 {manual_color}（系统为 {color}）"
        manual_updates.append((case_id, manual_color, "u_expert_01", note))

    _execmany(conn, """
        INSERT OR IGNORE INTO diagnostic_case
        (id, run_id, subject_id, case_code, report_template, status, published_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, cases_data)

    _execmany(conn, """
        INSERT OR IGNORE INTO diagnostic_signal
        (id, run_id, subject_id, domain, level, color, severity, classification,
         response_level, metric_snapshot_id, rule_execution_id, evidence)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, signals_data)

    _execmany(conn, """
        INSERT OR IGNORE INTO workflow_instance
        (id, case_id, template_version, state, flow_type, sla_deadline, escalated)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, workflows_data)

    # M4 双轨：用 UPDATE 写入 manual_color（幂等，重复 seed 也能刷新）
    now_iso = _now()
    for case_id, m_color, decided_by, note in manual_updates:
        conn.execute(
            """
            UPDATE diagnostic_case
            SET manual_color = ?, manual_note = ?, manual_decided_by = ?, manual_decided_at = ?
            WHERE id = ?
            """,
            (m_color, note, decided_by, now_iso, case_id),
        )
        # 同步 signal 的 manual_color
        conn.execute(
            """
            UPDATE diagnostic_signal
            SET manual_color = ?, manual_note = ?, manual_decided_by = ?, manual_decided_at = ?
            WHERE run_id IN (SELECT run_id FROM diagnostic_case WHERE id = ?)
              AND subject_id IN (SELECT subject_id FROM diagnostic_case WHERE id = ?)
            """,
            (m_color, note, decided_by, now_iso, case_id, case_id),
        )

    agree_count = sum(
        1 for i, u in enumerate(manual_updates)
        if u[0:1] and manual_color_map.get(i, colors_cycle[i % 4]) == colors_cycle[i % 4]
    )
    logger.info(
        f"诊断卡: {len(cases_data)} 张 / 信号: {len(signals_data)} 条 / 工作流: {len(workflows_data)} 个 / "
        f"人工标注: {len(manual_updates)} 条（一致 {agree_count}/{len(manual_updates)} = {agree_count * 100 // max(1, len(manual_updates))}%）"
    )


def seed_appeals(conn):
    """A.1 申诉管理 · 4 Tab 业务视图 · 实质化

    从已发布诊断卡中抽样生成 5-8 条申诉记录，覆盖 4 个 Tab：
    - 待裁决（APPEALED）：2-3 条
    - 我裁决的（APPROVED/REJECTED）：2-3 条
    - 全部历史：包含上述
    """
    logger.info("生成申诉管理 4 Tab 业务视图数据...")

    # 找一个有 manager 角色 + 有 rep 角色的 person_id 用于关联
    rep_users = [r[0] for r in conn.execute(
        "SELECT pa.person_id FROM position_assignment pa "
        "WHERE pa.position_code IN ('医药代表', '医药代表-YK') AND pa.is_current = 1 LIMIT 5"
    ).fetchall()]
    mgr_users = [r[0] for r in conn.execute(
        "SELECT pa.person_id FROM position_assignment pa "
        "WHERE pa.position_code IN ('地区经理', '区域经理', '大区经理') AND pa.is_current = 1 LIMIT 5"
    ).fetchall()]

    if not rep_users:
        logger.warning("无可用 rep user，跳过 appeal seed")
        return

    # 如果没有 manager 定岗（mock 数据阶段），用 rep 列表 fallback（MVP 简化）
    if not mgr_users:
        logger.info("未找到 manager 定岗，使用 rep fallback 作为裁决人（MVP 简化）")
        mgr_users = rep_users[1:] if len(rep_users) > 1 else rep_users

    # 找 6 张已发布/已反馈/已复核的诊断卡
    rows = conn.execute(
        """
        SELECT id, subject_id FROM diagnostic_case
        WHERE status IN ('PUBLISHED', 'FEEDBACK_PENDING', 'REVIEW_PENDING', 'REVIEWED')
        ORDER BY created_at DESC
        LIMIT 8
        """
    ).fetchall()

    if not rows:
        logger.warning("无可用 diagnostic_case，跳过 appeal seed")
        return

    now_iso = _now()
    sample_appeals = [
        {
            "reason": "本月招待对象为老客户维护（已签合同），属正常商务接待；平台误识别为新客户开发。",
            "evidence": json.dumps(["签到记录.pdf", "客户合同首页.jpg"], ensure_ascii=False),
            "status": "APPEALED",
            "decision": None,
            "decided_by": None,
            "comment": None,
        },
        {
            "reason": "本月异常 8 笔中 6 笔为学术会议餐费，符合合规要求；建议调整规则权重。",
            "evidence": json.dumps(["会议通知.pdf", "费用明细.xlsx"], ensure_ascii=False),
            "status": "APPROVED",
            "decision": "APPROVED",
            "comment": "经核查，6 笔确属合规学术会议招待；规则 L3 已调整。",
        },
        {
            "reason": "指标权重与本季度业务重点不匹配，本月为新品种推广期，招待费上行属正常。",
            "evidence": json.dumps(["Q3 推广计划.pdf", "新品种审批.pdf"], ensure_ascii=False),
            "status": "REJECTED",
            "decision": "REJECTED",
            "comment": "新品种推广仍需符合比例阈值；建议次月数据验证。",
        },
        {
            "reason": "医院停诊 3 天导致开发指标异常，非业务问题。",
            "evidence": json.dumps(["医院停诊通知.jpg"], ensure_ascii=False),
            "status": "APPEALED",
            "decision": None,
            "decided_by": None,
            "comment": None,
        },
        {
            "reason": "本月拜访计划已按时完成，规则误判为低效。",
            "evidence": json.dumps(["拜访记录.pdf", "GPS 轨迹.png"], ensure_ascii=False),
            "status": "PARTIAL",
            "decision": "PARTIAL",
            "comment": "部分采纳：拜访次数达标，但单次时长不足，规则阈值不调整。",
        },
        {
            "reason": "数据源延迟 2 天导致快照口径不一致。",
            "evidence": json.dumps(["数据源延迟说明.md"], ensure_ascii=False),
            "status": "APPROVED",
            "decision": "APPROVED",
            "comment": "数据源延迟属外部因素；本月诊断结果不计入考核。",
        },
    ]

    inserted = 0
    for i, (case_id, subject_id) in enumerate(rows[:len(sample_appeals)]):
        appeal = sample_appeals[i]
        appellant = rep_users[i % len(rep_users)]
        appeal_id = f"app_{_id('')[:12]}"
        decided_by = mgr_users[i % len(mgr_users)] if appeal["status"] != "APPEALED" else None
        decided_at = now_iso if decided_by else None

        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO appeal
                (id, case_id, appellant, reason, evidence, status, decision, decided_by, decided_at, comment, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    appeal_id, case_id, appellant, appeal["reason"],
                    appeal["evidence"], appeal["status"],
                    appeal.get("decision"), decided_by, decided_at,
                    appeal.get("comment"), now_iso,
                ),
            )
            inserted += 1
        except Exception as e:
            logger.warning(f"appeal seed 失败: {e}")

    logger.info(f"申诉记录: {inserted} 条（覆盖 4 Tab 业务视图）")


def seed_plans(conn):
    """A.2 改进计划 · 3 Tab 业务视图 · 实质化

    从已发布诊断卡中抽样生成 5-7 条 SMART 改进计划，覆盖 3 个 Tab：
    - mine（我提交的）：PENDING + APPROVED + REJECTED 各 1-2 条
    - pending（待我审批）：2 条 approval_status='PENDING'
    - all（全部历史）：包含上述
    """
    logger.info("生成改进计划 3 Tab 业务视图数据...")

    # 取 rep 角色作为 plan.owner
    rep_users = [r[0] for r in conn.execute(
        "SELECT pa.person_id FROM position_assignment pa "
        "WHERE pa.position_code IN ('医药代表', '医药代表-YK') AND pa.is_current = 1 LIMIT 5"
    ).fetchall()]
    # 取 manager 角色作为 plan.approved_by
    mgr_users = [r[0] for r in conn.execute(
        "SELECT pa.person_id FROM position_assignment pa "
        "WHERE pa.position_code IN ('地区经理', '区域经理', '大区经理') AND pa.is_current = 1 LIMIT 3"
    ).fetchall()]

    if not rep_users:
        logger.warning("无可用 rep user，跳过 plan seed")
        return
    if not mgr_users:
        mgr_users = rep_users[1:] if len(rep_users) > 1 else rep_users

    # 找 6 张已发布/已反馈的诊断卡
    rows = conn.execute(
        """
        SELECT id FROM diagnostic_case
        WHERE status IN ('PUBLISHED', 'FEEDBACK_PENDING', 'REVIEW_PENDING')
        ORDER BY created_at DESC
        LIMIT 7
        """
    ).fetchall()

    if not rows:
        logger.warning("无可用 diagnostic_case，跳过 plan seed")
        return

    now_iso = _now()

    # SMART 5 项：S(具体) M(可衡量) A(可达成) R(相关) T(时限)
    sample_plans = [
        {
            "owner": rep_users[0],
            "smart": [
                {"key": "S", "value": "将 D2.ENT 招待费费率从 12% 降至 9%"},
                {"key": "M", "value": "费率指标 fee_amount/revenue 下降 3pp"},
                {"key": "A", "value": "通过减少新客户开发招待、复用老客户维护场景"},
                {"key": "R", "value": "对接 Q3 经营目标：控费 + 提升利润率"},
                {"key": "T", "value": "2026-08-31 前完成"},
            ],
            "actions": [
                {"target_metric": "D2_RATE", "baseline": 0.12, "target": 0.09},
                {"target_metric": "D2_ENT_FEE", "baseline": 30.0, "target": 38.0},
            ],
            "due_at": "2026-08-31",
            "approval_status": "PENDING",
            "status": "PENDING",
        },
        {
            "owner": rep_users[1 % len(rep_users)],
            "smart": [
                {"key": "S", "value": "测试素标杆医院本月 D1 收入由 80 万提升至 100 万"},
                {"key": "M", "value": "标杆医院月销售额（D1 收入）"},
                {"key": "A", "value": "增加标杆医院拜访频次至 8 次/月"},
                {"key": "R", "value": "测试素成长期月权重 0.35，标杆医院权重 0.25"},
                {"key": "T", "value": "2026-08-31 前完成"},
            ],
            "actions": [
                {"target_metric": "D1_S1", "baseline": 80.0, "target": 100.0},
                {"target_metric": "D4_VISIT_FREQ", "baseline": 5.0, "target": 8.0},
            ],
            "due_at": "2026-08-31",
            "approval_status": "APPROVED",
            "status": "APPROVED",
            "approved_by": mgr_users[0],
        },
        {
            "owner": rep_users[2 % len(rep_users)],
            "smart": [
                {"key": "S", "value": "D5 进院率从 40% 提升至 60%"},
                {"key": "M", "value": "进院率 = 进院家数 / 目标家数"},
                {"key": "A", "value": "锁定 10 家重点开发医院，分配代表专项跟进"},
                {"key": "R", "value": "消化品种成熟期 D5 权重 0.3"},
                {"key": "T", "value": "2026-09-30 前完成"},
            ],
            "actions": [
                {"target_metric": "D5_A", "baseline": 0.40, "target": 0.60},
                {"target_metric": "D5_B", "baseline": 0.50, "target": 0.70},
            ],
            "due_at": "2026-09-30",
            "approval_status": "PENDING",
            "status": "PENDING",
        },
        {
            "owner": rep_users[3 % len(rep_users)],
            "smart": [
                {"key": "S", "value": "降低费用异常率至 5% 以下"},
                {"key": "M", "value": "异常笔数 / 总笔数"},
                {"key": "A", "value": "建立招待费场景预审清单 + 月度复盘"},
                {"key": "R", "value": "对接合规要求：6 笔以上异常需 P1 升级"},
                {"key": "T", "value": "2026-08-15 前完成"},
            ],
            "actions": [
                {"target_metric": "D2_ENT_FEE", "baseline": 25.0, "target": 35.0},
            ],
            "due_at": "2026-08-15",
            "approval_status": "REJECTED",
            "status": "REJECTED",
            "comment": "时限过紧，需延至 9 月；建议分阶段提交。",
        },
        {
            "owner": rep_users[4 % len(rep_users)],
            "smart": [
                {"key": "S", "value": "提升拜访质量分至 80+"},
                {"key": "M", "value": "D4 拜访质量分（AI 查房+人工抽检）"},
                {"key": "A", "value": "高价值客户 100% 覆盖会前资料准备"},
                {"key": "R", "value": "测试素成长期 Q3 拜访质量权重 0.2"},
                {"key": "T", "value": "2026-08-31 前完成"},
            ],
            "actions": [
                {"target_metric": "D4_QUALITY", "baseline": 65.0, "target": 80.0},
                {"target_metric": "D4_COVERAGE", "baseline": 0.70, "target": 0.85},
            ],
            "due_at": "2026-08-31",
            "approval_status": "APPROVED",
            "status": "APPROVED",
            "approved_by": mgr_users[1 % len(mgr_users)],
        },
        {
            "owner": rep_users[0],
            "smart": [
                {"key": "S", "value": "次月复核 D2 费率回落至 10% 以内"},
                {"key": "M", "value": "D2_RATE 环比"},
                {"key": "A", "value": "维持上月控费动作 + 增加 2 家标杆医院开发"},
                {"key": "R", "value": "Q3 KPI：综合费率 ≤ 10%"},
                {"key": "T", "value": "2026-09-30 前完成"},
            ],
            "actions": [
                {"target_metric": "D2_RATE", "baseline": 0.115, "target": 0.10},
            ],
            "due_at": "2026-09-30",
            "approval_status": "APPROVED",
            "status": "APPROVED",
            "approved_by": mgr_users[2 % len(mgr_users)],
        },
    ]

    inserted = 0
    for i, (case_row,) in enumerate(rows[:len(sample_plans)]):
        if i >= len(sample_plans):
            break
        case_id = case_row
        plan = sample_plans[i]
        plan_id = f"plan_{_id('')[:12]}"
        approved_by = plan.get("approved_by")
        approved_at = now_iso if approved_by else None

        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO improvement_plan
                (id, case_id, owner, smart_items, due_at, approval_status, approved_by, approved_at, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plan_id, case_id, plan["owner"],
                    json.dumps(plan["smart"], ensure_ascii=False),
                    plan["due_at"],
                    plan["approval_status"],
                    approved_by, approved_at,
                    plan["status"],
                    now_iso, now_iso,
                ),
            )

            # 为每个 action 写入 plan_action
            for j, action in enumerate(plan["actions"]):
                action_id = f"pa_{_id('')[:12]}"
                # 已审批的计划写入部分 actual（演示 checkpoint）
                actual = action.get("target", 0) * 0.4 if plan["approval_status"] == "APPROVED" else None
                checkpoint_at = now_iso if plan["approval_status"] == "APPROVED" else None
                conn.execute(
                    """
                    INSERT OR IGNORE INTO plan_action
                    (id, plan_id, target_metric, baseline, target, actual, checkpoint_at, note, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        action_id, plan_id,
                        action.get("target_metric"),
                        action.get("baseline"),
                        action.get("target"),
                        actual, checkpoint_at,
                        f"阶段{j+1}目标" if j == 0 else None,
                        now_iso,
                    ),
                )

            inserted += 1
        except Exception as e:
            logger.warning(f"plan seed 失败: {e}")

    logger.info(f"改进计划: {inserted} 条（覆盖 3 Tab 业务视图 · K-2 随访闭环）")


def seed_access_policies(conn):
    """生成 ABAC 权限策略示例"""
    logger.info("生成权限策略...")
    policies = [
        ("AP_001", "case:own", "subject.role==REP", "ALLOW", 100),
        ("AP_002", "case:subordinate", "subject.role in [MGR, ADMIN]", "ALLOW", 90),
        ("AP_003", "case:all", "subject.role==ADMIN", "ALLOW", 50),
        ("AP_004", "case:sensitive_field", "subject.role!=COMPLIANCE", "DENY", 200),
    ]
    _execmany(conn, """
        INSERT OR IGNORE INTO access_policy (id, resource_scope, subject_condition, effect, priority)
        VALUES (?, ?, ?, ?, ?)
    """, policies)


def main(reset: bool = False):
    """D2.ENT 招待费聚焦版 - 仅 seed 招待费诊断链路相关数据

    保留：主数据 / 指标(D2.ENT) / 规则(D2.ENT) / 项目(D2.ENT) / 招待费样本 / 诊断卡 / 申诉 / 改进计划 / 访问策略
    移除：D1/D4/D5 收入/活动/开发域 / xinhuasu 测试素 / M5-M10 验收套件 / 知识库 / 一人一院
    """
    logger.info("=" * 60)
    logger.info("招待费聚焦版 - Mock 数据生成器（D2.ENT only）")
    logger.info("=" * 60)

    # 初始化 schema
    init_db()

    with db_conn() as conn:
        # 基础主数据
        seed_master_data(conn)
        seed_data_contracts(conn)
        # 指标 / 规则 / 项目（D2.ENT 限定）
        seed_metrics(conn)
        seed_rules(conn)
        seed_projects(conn)
        # P0-1 / P0-3 多项目支撑（2026-07-25）
        seed_workflow_templates(conn)
        seed_strategies(conn)
        # D2.ENT 招待费数据链路
        seed_entertainment_sample(conn, sample_size=2000)
        seed_diagnostic_cases(conn)
        seed_appeals(conn)  # 申诉管理
        seed_plans(conn)    # 改进计划
        # 治理
        seed_access_policies(conn)
        conn.commit()

    logger.info("=" * 60)
    logger.info("✅ D2.ENT Mock 数据生成完成")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
