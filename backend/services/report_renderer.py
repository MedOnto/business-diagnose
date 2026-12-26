"""报告渲染服务 - Jinja2 模板 + HTML/PDF 生成

架构师方案 12.1 第 4 项"诊断卡模板"：
- 代表简版（个人五/六段式）
- 地区/区域完整版（八段式）
- 汇总报告

模板支持：
- 八段式字段：①基础信息 ②指标快照 ③灯色判定 ④跨域信号 ⑤根因候选 ⑥改进建议 ⑦申诉入口 ⑧跟踪计划
- 证据包注入
- 角色视图裁剪（个人卡仅本人+管理链可见）
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from loguru import logger

from models.database import db_conn


# ============================================================
# Jinja2 环境初始化
# ============================================================

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"

_jinja_env: Optional[Environment] = None


def get_jinja_env() -> Environment:
    """获取 Jinja2 环境（单例）"""
    global _jinja_env
    if _jinja_env is None:
        TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
        _jinja_env = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
            extensions=["jinja2.ext.do"],
        )
        # 注册自定义过滤器
        _jinja_env.filters["color_icon"] = _color_icon_filter
        _jinja_env.filters["color_label"] = _color_label_filter
        _jinja_env.filters["format_percent"] = _format_percent_filter
        _jinja_env.filters["format_money"] = _format_money_filter
    return _jinja_env


def _color_icon_filter(color: Optional[str]) -> str:
    """灯色图标"""
    return {
        "GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴", "BLACK": "⚫"
    }.get(color or "", "⚪")


def _color_label_filter(color: Optional[str]) -> str:
    """灯色标签"""
    return {
        "GREEN": "正常", "YELLOW": "关注", "RED": "异常", "BLACK": "严重"
    }.get(color or "", "未判定")


def _format_percent_filter(value: Any, decimals: int = 2) -> str:
    """格式化百分比"""
    try:
        return f"{float(value) * 100:.{decimals}f}%"
    except Exception:
        return str(value)


def _format_money_filter(value: Any, unit: str = "元") -> str:
    """格式化金额"""
    try:
        v = float(value)
        if abs(v) >= 10000:
            return f"{v/10000:.2f} 万元"
        return f"{v:.2f} {unit}"
    except Exception:
        return str(value)


# ============================================================
# 报告渲染
# ============================================================

def render_template(template_name: str, context: dict[str, Any]) -> str:
    """渲染 Jinja2 模板"""
    env = get_jinja_env()
    try:
        template = env.get_template(template_name)
        return template.render(**context)
    except Exception as e:
        logger.error(f"模板渲染失败 {template_name}: {e}")
        return f"<html><body><h1>渲染失败</h1><pre>{e}</pre></body></html>"


def render_rep_card(
    case_id: str,
    subject_info: dict[str, Any],
    signals: list[dict[str, Any]],
    metric_snapshots: list[dict[str, Any]],
    rule_executions: list[dict[str, Any]],
    suggestions: Optional[list[str]] = None,
    appeal_url: Optional[str] = None,
) -> str:
    """渲染代表简版诊断卡

    八段式：
    ①基础信息 ②指标快照 ③灯色判定 ④跨域信号 ⑤根因候选 ⑥改进建议 ⑦申诉入口 ⑧跟踪计划
    """
    context = {
        "case_id": case_id,
        "rendered_at": datetime.now().isoformat(),
        "subject": subject_info,
        "signals": signals,
        "metrics": metric_snapshots,
        "rule_executions": rule_executions,
        "suggestions": suggestions or [],
        "appeal_url": appeal_url or f"/api/v1/cases/{case_id}/appeals",
        "overall_color": _get_overall_color(signals),
    }
    return render_template("rep_card.j2", context)


def render_district_card(
    case_id: str,
    district_info: dict[str, Any],
    rep_cards_summary: list[dict[str, Any]],
    aggregate_metrics: dict[str, Any],
    signals: list[dict[str, Any]],
) -> str:
    """渲染地区层级诊断卡"""
    context = {
        "case_id": case_id,
        "rendered_at": datetime.now().isoformat(),
        "district": district_info,
        "rep_summary": rep_cards_summary,
        "aggregate": aggregate_metrics,
        "signals": signals,
        "overall_color": _get_overall_color(signals),
    }
    return render_template("district_card.j2", context)


def render_region_card(
    case_id: str,
    region_info: dict[str, Any],
    district_summary: list[dict[str, Any]],
    aggregate_metrics: dict[str, Any],
    signals: list[dict[str, Any]],
) -> str:
    """渲染区域层级诊断卡"""
    context = {
        "case_id": case_id,
        "rendered_at": datetime.now().isoformat(),
        "region": region_info,
        "district_summary": district_summary,
        "aggregate": aggregate_metrics,
        "signals": signals,
        "overall_color": _get_overall_color(signals),
    }
    return render_template("region_card.j2", context)


def render_summary_report(
    run_id: str,
    project_info: dict[str, Any],
    period: str,
    case_summaries: list[dict[str, Any]],
    overall_stats: dict[str, Any],
) -> str:
    """渲染汇总报告"""
    context = {
        "run_id": run_id,
        "project": project_info,
        "period": period,
        "rendered_at": datetime.now().isoformat(),
        "cases": case_summaries,
        "stats": overall_stats,
    }
    return render_template("summary_report.j2", context)


def _get_overall_color(signals: list[dict[str, Any]]) -> str:
    """取所有信号中最严的灯色"""
    severity = {"GREEN": 0, "YELLOW": 1, "RED": 2, "BLACK": 3}
    colors = [s.get("color") or s.get("level") for s in signals if s.get("color") or s.get("level")]
    if not colors:
        return "GREEN"
    return max(colors, key=lambda c: severity.get(c, 0))


# ============================================================
# 报告制品持久化
# ============================================================

def save_artifact(case_id: Optional[str], format: str, content: str,
                  object_uri: Optional[str] = None,
                  run_id: Optional[str] = None) -> str:
    """保存报告制品到数据库

    修复：原 schema 要求 case_id NOT NULL，但 run 级汇总报告无对应 case_id，
    导致 FK 约束失败。现 case_id 可空，run_id 可选，两者任一即可。
    """
    artifact_id = f"art_{uuid.uuid4().hex[:12]}"
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    with db_conn() as conn:
        conn.execute("""
            INSERT INTO report_artifact
            (id, case_id, run_id, format, object_uri, content, content_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (artifact_id, case_id, run_id, format, object_uri, content, content_hash))
    logger.info(f"报告制品已保存: {artifact_id} (case={case_id}, run={run_id}, format={format})")
    return artifact_id


def get_artifact(artifact_id: str) -> Optional[dict[str, Any]]:
    """查询报告制品"""
    with db_conn() as conn:
        cur = conn.execute("SELECT * FROM report_artifact WHERE id = ?", (artifact_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def list_artifacts(case_id: str) -> list[dict[str, Any]]:
    """列出诊断卡的所有报告制品"""
    with db_conn() as conn:
        cur = conn.execute(
            "SELECT id, case_id, format, object_uri, content_hash, created_at FROM report_artifact WHERE case_id = ? ORDER BY created_at DESC",
            (case_id,)
        )
        return [dict(row) for row in cur.fetchall()]


# ============================================================
# 默认模板生成（若 templates/ 目录为空）
# ============================================================

def ensure_default_templates():
    """确保默认模板存在（首次运行时创建）"""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

    defaults = {
        "rep_card.j2": _DEFAULT_REP_CARD_TEMPLATE,
        "district_card.j2": _DEFAULT_DISTRICT_CARD_TEMPLATE,
        "region_card.j2": _DEFAULT_REGION_CARD_TEMPLATE,
        "summary_report.j2": _DEFAULT_SUMMARY_REPORT_TEMPLATE,
    }
    for name, content in defaults.items():
        path = TEMPLATES_DIR / name
        if not path.exists():
            path.write_text(content, encoding="utf-8")
            logger.info(f"创建默认模板: {name}")


# ============================================================
# 默认模板内容
# ============================================================

_DEFAULT_REP_CARD_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <title>诊断卡 - {{ subject.name }}</title>
  <style>
    body { font-family: -apple-system, "PingFang SC", sans-serif; margin: 24px; color: #1a1a1a; }
    .header { background: #f5f5f5; padding: 16px; border-radius: 8px; margin-bottom: 16px; }
    .color-badge { font-size: 24px; padding: 4px 12px; border-radius: 12px; }
    .section { margin: 16px 0; padding: 12px; border-left: 3px solid #1890ff; }
    .signal { display: inline-block; margin: 4px; padding: 4px 8px; background: #f0f0f0; border-radius: 4px; }
    table { width: 100%; border-collapse: collapse; margin: 8px 0; }
    th, td { border: 1px solid #e8e8e8; padding: 8px; text-align: left; }
    th { background: #fafafa; }
    .red { color: #cf1322; }
    .black { color: #000; font-weight: bold; }
  </style>
</head>
<body>
  <div class="header">
    <h1>{{ overall_color | color_icon }} 诊断卡</h1>
    <p>代表：{{ subject.name }} | 品种：{{ subject.product or "—" }} | 周期：{{ subject.period or "—" }}</p>
    <p>诊断卡编号：{{ case_id }} | 渲染时间：{{ rendered_at }}</p>
  </div>

  <div class="section">
    <h2>① 基础信息</h2>
    <table>
      <tr><th>层级</th><td>{{ subject.org_level or "代表" }}</td><th>组织</th><td>{{ subject.org_name or "—" }}</td></tr>
      <tr><th>岗位</th><td>{{ subject.position or "—" }}</td><th>业务线</th><td>{{ subject.business_line or "—" }}</td></tr>
    </table>
  </div>

  <div class="section">
    <h2>② 指标快照</h2>
    <table>
      <tr><th>指标</th><th>值</th><th>单位</th><th>周期</th></tr>
      {% for m in metrics %}
      <tr><td>{{ m.name or m.metric_id }}</td><td>{{ m.value }}</td><td>{{ m.unit or "—" }}</td><td>{{ m.period }}</td></tr>
      {% endfor %}
    </table>
  </div>

  <div class="section">
    <h2>③ 灯色判定</h2>
    {% for s in signals %}
    <span class="signal">{{ s.color | color_icon }} {{ s.domain }}：{{ s.color | color_label }}
      {% if s.classification %}（{{ s.classification }}）{% endif %}
    </span>
    {% endfor %}
  </div>

  <div class="section">
    <h2>④ 跨域信号</h2>
    <p>（如有跨域根因候选将在此显示）</p>
  </div>

  <div class="section">
    <h2>⑤ 根因候选</h2>
    <p>（AI 生成的根因候选，需人审）</p>
  </div>

  <div class="section">
    <h2>⑥ 改进建议</h2>
    <ul>
      {% for s in suggestions %}
      <li>{{ s }}</li>
      {% endfor %}
    </ul>
  </div>

  <div class="section">
    <h2>⑦ 申诉入口</h2>
    <p>如对诊断结论有异议，可通过以下入口提交申诉：</p>
    <p>申诉入口：{{ appeal_url }}</p>
  </div>

  <div class="section">
    <h2>⑧ 跟踪计划</h2>
    <p>改进计划提交后将在此显示跟踪进度。</p>
  </div>
</body>
</html>
"""

_DEFAULT_DISTRICT_CARD_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>地区诊断卡 - {{ district.name }}</title></head>
<body>
  <h1>{{ overall_color | color_icon }} 地区诊断卡</h1>
  <p>地区：{{ district.name }} | 周期：{{ district.period or "—" }}</p>
  <h2>代表层汇总</h2>
  <table border="1">
    <tr><th>代表</th><th>灯色</th><th>分类</th><th>关键指标</th></tr>
    {% for r in rep_summary %}
    <tr><td>{{ r.name }}</td><td>{{ r.color | color_icon }}</td><td>{{ r.classification or "—" }}</td><td>{{ r.key_metric or "—" }}</td></tr>
    {% endfor %}
  </table>
  <h2>地区聚合指标</h2>
  <pre>{{ aggregate | tojson(indent=2) }}</pre>
</body></html>
"""

_DEFAULT_REGION_CARD_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>区域诊断卡 - {{ region.name }}</title></head>
<body>
  <h1>{{ overall_color | color_icon }} 区域诊断卡</h1>
  <p>区域：{{ region.name }} | 周期：{{ region.period or "—" }}</p>
  <h2>地区汇总</h2>
  <table border="1">
    <tr><th>地区</th><th>灯色</th><th>红/黄/绿/黑 数</th></tr>
    {% for d in district_summary %}
    <tr><td>{{ d.name }}</td><td>{{ d.color | color_icon }}</td><td>{{ d.distribution or "—" }}</td></tr>
    {% endfor %}
  </table>
</body></html>
"""

_DEFAULT_SUMMARY_REPORT_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>汇总报告 - {{ project.name }}</title></head>
<body>
  <h1>诊断汇总报告</h1>
  <p>项目：{{ project.name }} | 周期：{{ period }} | 运行ID：{{ run_id }}</p>
  <h2>整体统计</h2>
  <table border="1">
    <tr><th>出卡数</th><td>{{ stats.total_cases or 0 }}</td></tr>
    <tr><th>绿灯</th><td>{{ stats.green or 0 }}</td></tr>
    <tr><th>黄灯</th><td>{{ stats.yellow or 0 }}</td></tr>
    <tr><th>红灯</th><td>{{ stats.red or 0 }}</td></tr>
    <tr><th>黑灯</th><td>{{ stats.black or 0 }}</td></tr>
  </table>
  <h2>诊断卡列表</h2>
  <table border="1">
    <tr><th>对象</th><th>灯色</th><th>分类</th><th>响应级别</th></tr>
    {% for c in cases %}
    <tr><td>{{ c.subject_name }}</td><td>{{ c.color | color_icon }}</td><td>{{ c.classification or "—" }}</td><td>{{ c.response_level or "—" }}</td></tr>
    {% endfor %}
  </table>
</body></html>
"""
