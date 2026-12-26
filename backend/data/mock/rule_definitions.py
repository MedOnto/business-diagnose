"""规则定义 - 招待费聚焦版（D2.ENT + 通用 L1/L2 框架）

B1/B2 阶段（2026-07-25 招待费聚焦）：
- 规则从 YAML 文件迁移到此处（内联 DSL 字符串）
- seed_rules() 调用本模块的 RULE_DEFINITIONS 写入 rule_version 表
- 治理中心 UI 可基于相同 DSL 直接编辑/发布新版本

规则集划分（架构师 7.1）：
- L1 框架规则：通用灯色 / PDCA / 质量门禁 / SLA / 升级原则
- L2 域规则：S1 / Y/X / ABCD / 活动合规 / 招待费基础
- L3 项目规则：招待费 v4.20（代表/地区/区域）

使用：
    from data.mock.rule_definitions import RULE_DEFINITIONS
    for rv_id, dsl in RULE_DEFINITIONS.items():
        ...
"""
from __future__ import annotations


# ============================================================
# L1 框架规则
# ============================================================

L1_FRAMEWORK_RULES: dict[str, str] = {
    "RV_L1_001": """\
# L1 框架规则 - 通用灯色 / PDCA / 质量门禁 / 升级原则
# 架构师方案 7.1：L1 框架由经营管理 + 专业会签发布
# 冲突优先级：L1 约束域 > L3 项目 > L2 域 > L1 框架
---
ruleId: L1.FRAMEWORK.QUALITY_GATE
version: 1.0.0
layer: L1
scope:
  subjectType: ANY
  domain: ANY
qualityGate:
  completenessGte: 0.60
inputs:
  - completeness
  - hasSevereBreakpoint
decision:
  - when: "hasSevereBreakpoint == True"
    output:
      color: BLACK
      classification: DATA_BLOCKED
      responseLevel: P0
      action: ISSUE_REMEDIATION_TICKET
  - when: "completeness < 0.60"
    output:
      color: BLACK
      classification: DATA_BLOCKED
      responseLevel: P0
      action: ISSUE_REMEDIATION_TICKET
  - when: "completeness >= 0.60 and completeness < 0.95"
    output:
      color: YELLOW
      classification: DATA_PARTIAL
      responseLevel: P2
      action: SCAN_WITH_CAVEAT
  - otherwise:
      color: GREEN
      classification: DATA_READY
      responseLevel: null
      action: PROCEED
evidenceTemplate: "完整度=${completeness}，断点=${hasSevereBreakpoint}"
effectivePeriod:
  from: "2026-07-01"

---
ruleId: L1.FRAMEWORK.SLA
version: 1.0.0
layer: L1
scope:
  subjectType: ANY
  domain: ANY
qualityGate:
  completenessGte: 0.0
inputs:
  - color
  - daysSincePublished
  - isPlanApproved
  - consecutiveRedMonths
decision:
  - when: "color == 'BLACK' and daysSincePublished > 2"
    output:
      color: BLACK
      classification: SLA_BREACH
      responseLevel: P0
      action: ESCALATE_TO_SENIOR
  - when: "color == 'RED' and consecutiveRedMonths >= 2 and isPlanApproved == False"
    output:
      color: RED
      classification: PLAN_REQUIRED
      responseLevel: P1
      action: FORCE_PLAN
  - when: "color == 'RED' and daysSincePublished > 7"
    output:
      color: RED
      classification: SLA_BREACH
      responseLevel: P1
      action: ESCALATE
  - otherwise:
      color: null
      classification: SLA_OK
      responseLevel: null
      action: null
evidenceTemplate: "灯色=${color}，发布${daysSincePublished}天，连续红灯${consecutiveRedMonths}月"
effectivePeriod:
  from: "2026-07-01"

---
ruleId: L1.FRAMEWORK.NEWCOMER_EXEMPTION
version: 1.0.0
layer: L1
scope:
  subjectType: PERSON
  domain: ANY
qualityGate:
  completenessGte: 0.0
inputs:
  - monthsSinceJoined
  - isCompleteFirstTwoMonths
decision:
  - when: "monthsSinceJoined <= 2"
    output:
      color: GREEN
      classification: NEWCOMER_EXEMPT
      responseLevel: null
      action: LIGHT_SCAN_ONLY
  - when: "monthsSinceJoined == 3 and isCompleteFirstTwoMonths == False"
    output:
      color: YELLOW
      classification: NEWCOMER_EXTEND
      responseLevel: P2
      action: NEEDS_L3_APPROVAL
  - otherwise:
      color: null
      classification: NEWCOMER_FULL
      responseLevel: null
      action: FULL_SCAN
evidenceTemplate: "入职${monthsSinceJoined}月，前2月完整=${isCompleteFirstTwoMonths}"
effectivePeriod:
  from: "2026-07-01"
""",
}


# ============================================================
# L2 域规则 - D2 费用
# ============================================================

L2_D2_RULES: dict[str, str] = {
    "RV_L2_D2_001": """\
# D2 费用域规则 - Y/X 费率
# 架构师方案 5.3：D2 = Y/X（费用 / 收入）
# 招待费统一为 D2 子项 D2.ENT，不占用 D3
---
ruleId: D2.FEE.PERSON
version: 1.0.0
layer: L2
scope:
  subjectType: PERSON
  domain: D2
qualityGate:
  completenessGte: 0.95
inputs:
  - feeRate
  - peerMedianRate
  - isOutlier
decision:
  - when: "isOutlier == True and feeRate > peerMedianRate * 2"
    output:
      color: BLACK
      classification: SEVERE_FEE_ANOMALY
      responseLevel: P0
      action: COMPLIANCE_REVIEW
  - when: "feeRate > peerMedianRate * 1.5"
    output:
      color: RED
      classification: HIGH_FEE_RATE
      responseLevel: P1
      action: REQUIRE_EXPLANATION
  - when: "feeRate > peerMedianRate * 1.2"
    output:
      color: YELLOW
      classification: ELEVATED_FEE_RATE
      responseLevel: P2
      action: WATCH
  - otherwise:
      color: GREEN
      classification: NORMAL_FEE
      responseLevel: null
      action: null
evidenceTemplate: "费率=${feeRate}，同群中位=${peerMedianRate}，离群=${isOutlier}"
effectivePeriod:
  from: "2026-07-01"

---
ruleId: D2.FEE.DISTRICT
version: 1.0.0
layer: L2
scope:
  subjectType: DISTRICT
  domain: D2
qualityGate:
  completenessGte: 0.95
inputs:
  - feeRate
  - regionalMedianRate
  - lineRankPercentile
decision:
  - when: "feeRate > regionalMedianRate * 1.5"
    output:
      color: RED
      classification: HIGH_FEE_RATE
      responseLevel: P1
      action: REQUIRE_PLAN
  - when: "lineRankPercentile > 0.8"
    output:
      color: RED
      classification: TOP_FEE_RANK
      responseLevel: P1
      action: REQUIRE_PLAN
  - when: "feeRate > regionalMedianRate * 1.2"
    output:
      color: YELLOW
      classification: ELEVATED_FEE_RATE
      responseLevel: P2
      action: WATCH
  - otherwise:
      color: GREEN
      classification: NORMAL_FEE
      responseLevel: null
      action: null
evidenceTemplate: "地区费率=${feeRate}，区域中位=${regionalMedianRate}，分线排名分位=${lineRankPercentile}"
effectivePeriod:
  from: "2026-07-01"
""",
}


# ============================================================
# L3 项目规则 - 招待费 v4.20
# ============================================================

L3_ENT_V420_RULES: dict[str, str] = {
    "RV_L3_ENT_420": """\
# D2 招待费代表专项 v4.20 - 业绩分组 + 费用分组 + 全员评分
# 附件5 v4.20：业绩得分(0-55) + 费用得分(0-45) = 100
# 业绩分组 v4.16：GREEN(40-55) / YELLOW(15-40) / RED(0-15) 基础分
# 费用分组 v4.17：GREEN(32-45) / YELLOW(13-32) / RED(0-13) 基础分
# 12,000元硬信号，非入池门槛；全员扫描评分
# 仅风险/关注强制反馈，其他绿灯不强制反馈
# AI 不得自动 PIP/淘汰/扣绩效
---
ruleId: D2.ENT.REP.V4_20
version: 4.20.0
layer: L3
scope:
  subjectType: PERSON
  domain: D2
  subDomain: ENTERTAINMENT
qualityGate:
  completenessGte: 0.95
inputs:
  - perfGroup
  - feeGroup
  - perfScore
  - feeScore
  - totalScore
  - perfRankPercentile
  - feeRankPercentile
  - monthlyAmount
  - exceedHardSignal
decision:
  # 硬信号触发：12,000元超标
  - when: "exceedHardSignal == True"
    output:
      color: RED
      classification: HARD_SIGNAL_TRIGGERED
      responseLevel: P1
      action: FORCE_FEEDBACK_AND_REVIEW
      hardSignal: "MONTHLY_AMOUNT_EXCEED_12000"
  # 双红：风险类（P0）
  - when: "perfGroup == 'RED' and feeGroup == 'RED'"
    output:
      color: RED
      classification: RISK
      responseLevel: P0
      action: FORCE_FEEDBACK_IMMEDIATE_PLAN
  # 红 + 黄：风险类
  - when: "(perfGroup == 'RED' and feeGroup == 'YELLOW') or (perfGroup == 'YELLOW' and feeGroup == 'RED')"
    output:
      color: RED
      classification: RISK
      responseLevel: P0
      action: FORCE_FEEDBACK_IMMEDIATE_PLAN
  # 双黄或红+绿：关注类
  - when: "(perfGroup == 'YELLOW' and feeGroup == 'YELLOW') or (perfGroup == 'RED' and feeGroup == 'GREEN') or (perfGroup == 'GREEN' and feeGroup == 'RED')"
    output:
      color: YELLOW
      classification: CONCERN
      responseLevel: P1
      action: FORCE_FEEDBACK
  # 黄 + 绿：关注类（轻）
  - when: "(perfGroup == 'YELLOW' and feeGroup == 'GREEN') or (perfGroup == 'GREEN' and feeGroup == 'YELLOW')"
    output:
      color: YELLOW
      classification: CONCERN_LIGHT
      responseLevel: P2
      action: WATCH
  # 双绿：正常
  - otherwise:
      color: GREEN
      classification: NONE
      responseLevel: null
      action: NO_FEEDBACK_REQUIRED
evidenceTemplate: "业绩组=${perfGroup}(${perfScore}分,分位${perfRankPercentile})，费用组=${feeGroup}(${feeScore}分,分位${feeRankPercentile})，总分=${totalScore}，月度金额=${monthlyAmount}"
effectivePeriod:
  from: "2026-07-15"

---
ruleId: D2.ENT.REP.V4_20.PERF_GROUP
version: 4.20.0
layer: L3
scope:
  subjectType: PERSON
  domain: D2
  subDomain: ENTERTAINMENT
qualityGate:
  completenessGte: 0.95
inputs:
  - achievementRate
  - peerMedianRate
  - rankPercentile
decision:
  # v4.16 业绩分组：基础分 GREEN(40-55) / YELLOW(15-40) / RED(0-15)
  - when: "achievementRate < 0.5"
    output:
      perfGroup: RED
      baseScore: 0
      reason: "达成率<50%"
  - when: "achievementRate < 0.7"
    output:
      perfGroup: RED
      baseScore: 5
      reason: "达成率50-70%"
  - when: "achievementRate < 0.85"
    output:
      perfGroup: YELLOW
      baseScore: 20
      reason: "达成率70-85%"
  - when: "achievementRate < 1.0"
    output:
      perfGroup: YELLOW
      baseScore: 30
      reason: "达成率85-100%"
  - when: "achievementRate < 1.2"
    output:
      perfGroup: GREEN
      baseScore: 45
      reason: "达成率100-120%"
  - otherwise:
      perfGroup: GREEN
      baseScore: 55
      reason: "达成率>=120%"
evidenceTemplate: "业绩组=${perfGroup}，达成率=${achievementRate}，同群中位=${peerMedianRate}，分位=${rankPercentile}"
effectivePeriod:
  from: "2026-07-15"

---
ruleId: D2.ENT.REP.V4_20.FEE_GROUP
version: 4.20.0
layer: L3
scope:
  subjectType: PERSON
  domain: D2
  subDomain: ENTERTAINMENT
qualityGate:
  completenessGte: 0.95
inputs:
  - feeRate
  - peerMedianRate
  - rankPercentile
decision:
  # v4.17 费用分组：基础分 GREEN(32-45) / YELLOW(13-32) / RED(0-13)
  - when: "feeRate > peerMedianRate * 2"
    output:
      feeGroup: RED
      baseScore: 0
      reason: "费率>同群2倍"
  - when: "feeRate > peerMedianRate * 1.5"
    output:
      feeGroup: RED
      baseScore: 8
      reason: "费率>同群1.5倍"
  - when: "feeRate > peerMedianRate * 1.3"
    output:
      feeGroup: YELLOW
      baseScore: 18
      reason: "费率>同群1.3倍"
  - when: "feeRate > peerMedianRate * 1.1"
    output:
      feeGroup: YELLOW
      baseScore: 25
      reason: "费率>同群1.1倍"
  - when: "feeRate > peerMedianRate * 0.9"
    output:
      feeGroup: GREEN
      baseScore: 35
      reason: "费率接近同群"
  - otherwise:
      feeGroup: GREEN
      baseScore: 45
      reason: "费率<同群90%"
evidenceTemplate: "费用组=${feeGroup}，费率=${feeRate}，同群中位=${peerMedianRate}，分位=${rankPercentile}"
effectivePeriod:
  from: "2026-07-15"
""",
    "RV_L3_ENT_DISTRICT_420": """\
# D2 招待费地区专项 v4.20 - 附件7
# 地区分线对标；风险/关注输出
# 地区新增规则，不得宣称与代表完全一致却用不同公式
---
ruleId: D2.ENT.DISTRICT.V4_20
version: 4.20.0
layer: L3
scope:
  subjectType: DISTRICT
  domain: D2
  subDomain: ENTERTAINMENT
qualityGate:
  completenessGte: 0.95
inputs:
  - districtFeeRate
  - regionMedianRate
  - lineRankPercentile
  - riskRepCount
  - concernRepCount
  - totalRepCount
  - avgTotalScore
decision:
  # 高风险代表占比高 + 费率超出
  - when: "districtFeeRate > regionMedianRate * 1.5 and riskRepCount > 0"
    output:
      color: RED
      classification: HIGH_RISK
      responseLevel: P0
      action: REQUIRE_PLAN_IMMEDIATE
  # 风险代表数 >= 1 或费率显著高
  - when: "riskRepCount >= 1 or districtFeeRate > regionMedianRate * 1.5"
    output:
      color: RED
      classification: RISK
      responseLevel: P1
      action: REQUIRE_PLAN
  # 关注占比 > 30% 或分线排名后 20%
  - when: "(riskRepCount + concernRepCount) / totalRepCount > 0.3 or lineRankPercentile > 0.8"
    output:
      color: YELLOW
      classification: CONCERN
      responseLevel: P2
      action: WATCH
  # 平均分较低
  - when: "avgTotalScore < 60"
    output:
      color: YELLOW
      classification: LOW_AVG_SCORE
      responseLevel: P2
      action: WATCH
  - otherwise:
      color: GREEN
      classification: NORMAL
      responseLevel: null
      action: null
evidenceTemplate: "地区费率=${districtFeeRate}，区域中位=${regionMedianRate}，分线分位=${lineRankPercentile}，风险${riskRepCount}/关注${concernRepCount}/${totalRepCount}，均分=${avgTotalScore}"
effectivePeriod:
  from: "2026-07-15"
""",
    "RV_L3_ENT_REGION_420": """\
# D2 招待费区域专项 v4.20 - 附件9
# 3 指标试算：额度使用率 / 亮灯占比 / 集中度
# 个人灯色不反向改写区域灯色
# 区域 1 红 + 2 绿至少为黄；不得被多数绿灯稀释
---
ruleId: D2.ENT.REGION.V4_20
version: 4.20.0
layer: L3
scope:
  subjectType: REGION
  domain: D2
  subDomain: ENTERTAINMENT
qualityGate:
  completenessGte: 0.95
inputs:
  - quotaUtilizationRate
  - redLightRatio
  - concentrationIndex
  - riskDistrictCount
  - totalDistrictCount
  - topRepShare
decision:
  # 额度超标 + 集中度高
  - when: "quotaUtilizationRate > 1.0 and concentrationIndex > 0.7"
    output:
      color: BLACK
      classification: SEVERE_QUOTA_BREACH
      responseLevel: P0
      action: ESCALATE_AND_COMPLIANCE_REVIEW
  # 额度超标 或 风险地区多
  - when: "quotaUtilizationRate > 1.0 or riskDistrictCount >= 2"
    output:
      color: RED
      classification: HIGH_RISK
      responseLevel: P1
      action: REQUIRE_PLAN
  # 红灯占比 > 30% 或集中度 > 0.5
  - when: "redLightRatio > 0.3 or concentrationIndex > 0.5"
    output:
      color: YELLOW
      classification: CONCERN
      responseLevel: P2
      action: WATCH
  # 单人占比 > 30%（集中度信号）
  - when: "topRepShare > 0.3"
    output:
      color: YELLOW
      classification: CONCENTRATION_RISK
      responseLevel: P2
      action: WATCH
  - otherwise:
      color: GREEN
      classification: NORMAL
      responseLevel: null
      action: null
evidenceTemplate: "额度使用率=${quotaUtilizationRate}，红灯占比=${redLightRatio}，集中度=${concentrationIndex}，风险地区${riskDistrictCount}/${totalDistrictCount}，TOP代表占比=${topRepShare}"
effectivePeriod:
  from: "2026-07-15"

---
ruleId: D2.ENT.REGION.PERSONAL_ASSIST.V4_20
version: 4.20.0
layer: L3
scope:
  subjectType: REGION_MANAGER
  domain: D2
  subDomain: ENTERTAINMENT
qualityGate:
  completenessGte: 0.95
inputs:
  - personalQuotaUtilization
  - personalFeeRate
  - peerMedianRate
  - subordinateRiskCount
decision:
  # 个人灯色不反向改写区域灯色，仅辅助提示
  - when: "personalQuotaUtilization > 1.0"
    output:
      color: RED
      classification: PERSONAL_QUOTA_BREACH
      responseLevel: P1
      action: PERSONAL_REVIEW
      note: "个人辅助灯色，不反向改写区域灯色"
  - when: "personalFeeRate > peerMedianRate * 1.5"
    output:
      color: RED
      classification: PERSONAL_HIGH_FEE
      responseLevel: P1
      action: PERSONAL_REVIEW
      note: "个人辅助灯色，不反向改写区域灯色"
  - when: "subordinateRiskCount >= 3"
    output:
      color: YELLOW
      classification: SUBORDINATE_RISK
      responseLevel: P2
      action: WATCH
      note: "下属风险信号，需关注"
  - otherwise:
      color: GREEN
      classification: NORMAL
      responseLevel: null
      action: null
evidenceTemplate: "个人额度使用率=${personalQuotaUtilization}，个人费率=${personalFeeRate}，同群中位=${peerMedianRate}，下属风险数=${subordinateRiskCount}"
effectivePeriod:
  from: "2026-07-15"
""",
}


# ============================================================
# 规则集元数据（rule_set 写入用）
# ============================================================

RULE_SETS: list[tuple[str, str, str, str | None, str, str, str | None]] = [
    # (id, code, name, domain, layer, description, project_id)
    # P0-2 多项目支撑（2026-07-25）：project_id 为 NULL 表示全局共享，非 NULL 为项目独占
    ("RS_L1_FRAMEWORK", "L1_FRAMEWORK", "框架规则", None, "L1", "通用灯色/PDCA/质量门禁/升级原则", None),
    ("RS_L2_D2", "L2_D2_EXPENSE", "费用域规则", "D2", "L2", "Y/X 费率判定", None),
    ("RS_L3_ENT_REP_V420", "L3_ENT_REP_V4_20", "招待费代表 v4.20", "D2.ENT", "L3", "代表层全员评分+风险/关注", "P_ENT"),
    ("RS_L3_ENT_DISTRICT_V420", "L3_ENT_DISTRICT_V4_20", "招待费地区 v4.20", "D2.ENT", "L3", "地区分线对标+风险/关注", "P_ENT"),
    ("RS_L3_ENT_REGION_V420", "L3_ENT_REGION_V4_20", "招待费区域 v4.20", "D2.ENT", "L3", "区域额度/亮灯/集中度", "P_ENT"),
]


# ============================================================
# 规则版本元数据
# ============================================================
# (id, ruleset_id, version, layer, status, approver, effective_from, change_note, project_id)

RULE_VERSION_METADATA: list[tuple[str, str, str, str, str, str, str, str, str | None]] = [
    # P0-2：L1/L2 全局共享（project_id=NULL），L3 招待费项目独占（project_id=P_ENT）
    ("RV_L1_001", "RS_L1_FRAMEWORK", "1.0.0", "L1", "APPROVED", "admin", "2026-07-01", "框架规则基线", None),
    ("RV_L2_D2_001", "RS_L2_D2", "1.0.0", "L2", "APPROVED", "admin", "2026-07-01", "D2 费率判定基线", None),
    ("RV_L3_ENT_420", "RS_L3_ENT_REP_V420", "4.20.0", "L3", "APPROVED", "admin", "2026-07-15", "v4.20 全员评分 + 风险/关注", "P_ENT"),
    ("RV_L3_ENT_DISTRICT_420", "RS_L3_ENT_DISTRICT_V420", "4.20.0", "L3", "APPROVED", "admin", "2026-07-15", "v4.20 地区专项", "P_ENT"),
    ("RV_L3_ENT_REGION_420", "RS_L3_ENT_REGION_V420", "4.20.0", "L3", "APPROVED", "admin", "2026-07-15", "v4.20 区域专项", "P_ENT"),
]


# ============================================================
# 规则与项目绑定（P0-2 多项目支撑）
# ============================================================
# 键为 rule_version_id，值为 project_id（None 表示全局共享）
# 这是 RULE_VERSION_METADATA 中 project_id 字段的另一种访问方式

RULE_PROJECT_BINDINGS: dict[str, str | None] = {
    rv_id: project_id
    for rv_id, _, _, _, _, _, _, _, project_id in RULE_VERSION_METADATA
}


# ============================================================
# 全部规则定义（按 rule_version_id 索引 DSL 字符串）
# ============================================================

RULE_DEFINITIONS: dict[str, str] = {
    **L1_FRAMEWORK_RULES,
    **L2_D2_RULES,
    **L3_ENT_V420_RULES,
}


__all__ = [
    "L1_FRAMEWORK_RULES",
    "L2_D2_RULES",
    "L3_ENT_V420_RULES",
    "RULE_DEFINITIONS",
    "RULE_SETS",
    "RULE_VERSION_METADATA",
    "RULE_PROJECT_BINDINGS",
]
