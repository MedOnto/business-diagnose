"""项目版本就绪性校验（§3.3 修复 validate 桩）

替代 `api/projects.validate_project_version` 原先固定返回 `passed:True` 的桩，
真实校验版本依赖完整性：
- 对象范围（subject_scope）非空
- 规则包（已发布 rule_version）存在
- 指标包（metric_definition）存在
- 数据契约/采集批次就绪
- 审批流模板（workflow_template）存在
- 报告模板（按 project_type 插件）

纯函数、可单测、可降级：任一检查异常不影响其他检查；校验失败仅返回 blockers，
不抛异常、不阻塞查询。
"""
from __future__ import annotations

from typing import Any, Optional

from loguru import logger

from models.database import db_conn


def validate_project_version(version_id: str) -> dict[str, Any]:
    """校验项目版本配置完整性。

    Returns:
        {
          "version_id": str,
          "valid": bool,
          "checks": [{"item": str, "passed": bool, "detail": str}, ...],
        }
    """
    checks: list[dict[str, Any]] = []

    with db_conn() as conn:
        # 版本存在性
        cur = conn.execute("SELECT * FROM project_version WHERE id = ?", (version_id,))
        row = cur.fetchone()
        if not row:
            return {
                "version_id": version_id,
                "valid": False,
                "checks": [{"item": "version_exists", "passed": False, "detail": "项目版本不存在"}],
            }

        pv = dict(row)
        project_id = pv.get("project_id")

        # 1. 对象范围
        try:
            cur = conn.execute(
                "SELECT COUNT(*) AS c FROM subject_scope WHERE project_version_id = ?",
                (version_id,),
            )
            n = cur.fetchone()["c"]
            checks.append({
                "item": "subject_scope",
                "passed": n > 0,
                "detail": f"{n} 个对象范围配置" if n > 0 else "未配置诊断对象范围",
            })
        except Exception as e:
            checks.append({"item": "subject_scope", "passed": False, "detail": f"检查异常: {e}"})

        # 2. 规则包（本项目 + 全局共享，已发布）
        try:
            cur = conn.execute(
                """SELECT COUNT(*) AS c FROM rule_version rv
                   LEFT JOIN rule_set rs ON rs.id = rv.ruleset_id
                   WHERE rv.approval_status IN ('ACTIVE','APPROVED')
                     AND (rv.project_id = ? OR rv.project_id IS NULL)""",
                (project_id,),
            )
            n = cur.fetchone()["c"]
            checks.append({
                "item": "rule_packages",
                "passed": n > 0,
                "detail": f"{n} 个已发布规则版本可用" if n > 0 else "无可用规则版本",
            })
        except Exception as e:
            checks.append({"item": "rule_packages", "passed": False, "detail": f"检查异常: {e}"})

        # 3. 指标包
        try:
            cur = conn.execute("SELECT COUNT(*) AS c FROM metric_definition")
            n = cur.fetchone()["c"]
            checks.append({
                "item": "metric_packages",
                "passed": n > 0,
                "detail": f"{n} 个指标定义" if n > 0 else "无指标定义",
            })
        except Exception as e:
            checks.append({"item": "metric_packages", "passed": False, "detail": f"检查异常: {e}"})

        # 4. 数据契约/采集批次就绪（当月）
        try:
            from datetime import datetime
            period = datetime.now().strftime("%Y-%m")
            cur = conn.execute(
                "SELECT COUNT(*) AS c FROM ingestion_batch WHERE period = ?", (period,)
            )
            n = cur.fetchone()["c"]
            checks.append({
                "item": "data_contracts",
                "passed": n > 0,
                "detail": f"本月 {n} 个采集批次" if n > 0 else "本月暂无采集批次",
            })
        except Exception as e:
            checks.append({"item": "data_contracts", "passed": False, "detail": f"检查异常: {e}"})

        # 5. 审批流模板
        try:
            cur = conn.execute(
                "SELECT COUNT(*) AS c FROM workflow_template WHERE project_id = ? OR project_id IS NULL",
                (project_id,),
            )
            n = cur.fetchone()["c"]
            checks.append({
                "item": "workflow_templates",
                "passed": n > 0,
                "detail": f"{n} 个审批流模板" if n > 0 else "无审批流模板",
            })
        except Exception as e:
            checks.append({"item": "workflow_templates", "passed": False, "detail": f"检查异常: {e}"})

        # 6. 报告模板（按 project_type 插件；不存在则使用默认，标记 through）
        try:
            project_type = (pv.get("project_type") or "ENTERTAINMENT").upper()
            # 轻量检查：插件表/目录是否存在该项目类型（可选）
            try:
                from api.plugins import get_plugin
                plugin = get_plugin(project_type)
                ok = plugin is not None
                detail = f"插件 {project_type} 已注册" if ok else f"未注册 {project_type} 插件，使用默认模板"
            except Exception:
                ok = True
                detail = f"使用默认报告模板（project_type={project_type}）"
            checks.append({"item": "report_templates", "passed": ok, "detail": detail})
        except Exception as e:
            checks.append({"item": "report_templates", "passed": True, "detail": f"默认模板（{e}）"})

    valid = all(c["passed"] for c in checks)
    blockers = [c["item"] for c in checks if not c["passed"]]
    logger.info(f"[project_validator] version={version_id} valid={valid} blockers={blockers}")
    return {
        "version_id": version_id,
        "valid": valid,
        "blockers": blockers,
        "checks": checks,
    }


__all__ = ["validate_project_version"]
