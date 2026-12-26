import asyncio
import json
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from pymysql.err import IntegrityError

from api import cases, runs
from models.schemas import AppealCreate, CasePublishRequest, DiagnosticRunCreate
from services import diagnosis_orchestrator, rule_engine, snapshot_service, task_service, workflow_engine


@pytest.fixture
def db(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = lambda cursor, row: dict(zip((col[0] for col in cursor.description), row))
    connection.executescript("""
        CREATE TABLE diagnostic_project (id, domain_scope);
        CREATE TABLE project_version (id, project_id, ten_field_spec);
        CREATE TABLE subject (id, subject_type, org_id);
        CREATE TABLE subject_scope (id, project_version_id, org_level, selector);
        CREATE TABLE metric_definition (id, metric_code, domain);
        CREATE TABLE metric_snapshot (id, run_id, subject_id, metric_id, period, value, lineage, created_at);
        CREATE TABLE organization (id, org_code, org_level, parent_id);
        CREATE TABLE organization_snapshot (id, tree_version, effective_at, frozen_tree_json);
        CREATE TABLE rule_set (id, layer);
        CREATE TABLE rule_version (id, dsl, version, approval_status, project_id, ruleset_id);
        CREATE TABLE rule_execution (id, run_id, rule_version_id, subject_id, inputs_hash, outputs,
                                     evidence, executed_at, frozen_context, frozen_dsl);
        CREATE TABLE diagnostic_run (
            id PRIMARY KEY, project_version_id, period, scope_id, status, started_at, progress,
            completed_at, error_msg, original_run_id, requested_by, idempotency_key, org_snapshot_id,
            result_reason, UNIQUE(requested_by, idempotency_key)
        );
        CREATE TABLE diagnostic_case (
            id PRIMARY KEY, run_id, subject_id, subject_type, case_code, overall_color, classification,
            response_level, workflow_state, status, created_at, published_at, input_snapshot_ids
        );
        CREATE TABLE diagnostic_signal (
            id, run_id, subject_id, domain, level, color, severity, classification, response_level,
            metric_snapshot_id, rule_execution_id, evidence
        );
        CREATE TABLE workflow_instance (
            id, case_id, template_version, state, flow_type, sla_deadline, escalated, created_at, updated_at
        );
        CREATE TABLE task (
            id, workflow_id, case_id, assignee, action, due_at, status, priority, payload
        );
        CREATE TABLE appeal (id, case_id, appellant, reason, evidence, status, created_at);
        CREATE TABLE audit_event (id, actor, action, resource, resource_id, purpose, occurred_at);
        INSERT INTO diagnostic_project VALUES ('p', 'D2,D4');
        INSERT INTO project_version VALUES ('v', 'p', '{"metric_scope":["D2","D4"]}');
        INSERT INTO subject VALUES ('a', 'PERSON', 'org'), ('b', 'PERSON', 'org');
        INSERT INTO subject_scope VALUES
            ('empty', 'v', 'PERSON', 'missing'), ('other', 'other_version', 'PERSON', 'org');
        INSERT INTO metric_definition VALUES ('fees', 'D2_AMOUNT', 'D2'), ('events', 'D4_EVENTS', 'D4');
        INSERT INTO metric_snapshot VALUES
            ('ma', NULL, 'a', 'fees', '2026-05', 10, '{}', '2026-05-31'),
            ('mb', NULL, 'a', 'fees', '2026-06', 90, '{}', '2026-06-30'),
            ('mc', NULL, 'a', 'events', '2026-05', 8, '{}', '2026-05-31'),
            ('md', NULL, 'b', 'fees', '2026-05', 99, '{}', '2026-05-31');
        INSERT INTO rule_set VALUES ('r', 'L2');
    """)
    for key, project, logical_id, domain, metric, threshold in (
        ("a_shared", None, "fees", "D2", "D2_AMOUNT", 5),
        ("z_project", "p", "fees", "D2", "D2_AMOUNT", 50),
        ("r_events", "p", "events", "D4", "D4_EVENTS", 5),
    ):
        dsl = json.dumps({
            "ruleId": logical_id, "version": "1.0",
            "scope": {"domain": domain, "subjectType": "ANY"},
            "inputs": [metric], "qualityGate": {"completenessGte": 1},
            "decision": [{"when": f"{metric} > {threshold}", "output": {"color": "RED"}},
                         {"output": {"color": "GREEN"}}],
        })
        connection.execute("INSERT INTO rule_version VALUES (?, ?, '1.0', 'ACTIVE', ?, 'r')", (key, dsl, project))
    connection.commit()

    @contextmanager
    def db_conn():
        try:
            with connection:
                yield connection
        except sqlite3.IntegrityError as exc:
            raise IntegrityError(1062, str(exc)) from exc

    for module in (cases, runs, diagnosis_orchestrator, rule_engine, snapshot_service, workflow_engine, task_service):
        monkeypatch.setattr(module, "db_conn", db_conn)
    for module in (runs, cases):
        monkeypatch.setattr(module, "log_audit", lambda **kwargs: None)
        monkeypatch.setattr(module, "publish_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(cases, "can_view_case", lambda *args, **kwargs: (True, ""))
    async def diagnose(**kwargs):
        return diagnosis_orchestrator.run_diagnostic(**kwargs)
    monkeypatch.setattr(runs, "run_diagnostic", diagnose)
    yield connection
    connection.close()


USER = SimpleNamespace(user_id="operator")


def start_run(**kwargs):
    return asyncio.run(runs.create_diagnostic_run(
        DiagnosticRunCreate(project_version_id="v", period="2026-05", **kwargs), USER,
    ))


def test_month_domain_evidence_and_frozen_rule(db):
    run_id = start_run()["run_id"]
    card = db.execute("SELECT * FROM diagnostic_case WHERE run_id = ? AND subject_id = 'a'", (run_id,)).fetchone()
    evidence = asyncio.run(cases.get_case_evidence(card["id"], USER))
    assert {signal["domain"]: signal["color"] for signal in evidence["signals"]} == {"D2": "GREEN", "D4": "RED"}
    assert {snapshot["id"] for snapshot in evidence["metric_snapshots"]} == {"ma", "mc"}
    assert {record["rule_version_id"] for record in evidence["rule_executions"]} == {"z_project", "r_events"}
    db.execute("UPDATE rule_version SET dsl = '{}'")
    db.execute("UPDATE metric_snapshot SET value = 777")
    assert sorted(result.color for result in rule_engine.replay_run(run_id)) == ["BLACK", "GREEN", "RED", "RED"]
    assert rule_engine.verify_run_replay(run_id)["status"] == "MATCH"
    db.execute("UPDATE diagnostic_signal SET color = 'YELLOW' WHERE run_id = ?", (run_id,))
    assert rule_engine.verify_run_replay(run_id)["signal_differences"] == 4


def test_explicit_scope_and_idempotency(db):
    first = start_run(scope_id="empty", idempotency_key="submit")
    assert start_run(scope_id="empty", idempotency_key="submit") == first
    assert db.execute("SELECT result_reason FROM diagnostic_run").fetchone()["result_reason"]
    assert db.execute("SELECT COUNT(*) AS n FROM diagnostic_case").fetchone()["n"] == 0
    with pytest.raises(runs.HTTPException) as cross_version:
        start_run(scope_id="other")
    assert cross_version.value.status_code == 422
    with pytest.raises(runs.HTTPException) as reused_key:
        start_run(idempotency_key="submit")
    assert reused_key.value.status_code == 409


def test_failure_and_retry_return_stored_status(db):
    db.execute("UPDATE rule_version SET approval_status = 'RETIRED'")
    failed = start_run()
    assert failed["status"] == "FAILED"
    db.execute("UPDATE rule_version SET approval_status = 'ACTIVE'")
    retry = asyncio.run(runs.retry_diagnostic_run(failed["run_id"], USER))
    assert retry["status"] == "COMPLETED"
    detail = asyncio.run(runs.get_diagnostic_run(retry["run_id"], USER))
    assert detail["status"] == retry["status"]
    assert detail["original_run_id"] == failed["run_id"]


def test_publish_is_atomic_and_reuses_generated_workflow(db, monkeypatch):
    run_id = start_run()["run_id"]
    card_id = db.execute("SELECT id FROM diagnostic_case WHERE run_id = ?", (run_id,)).fetchone()["id"]
    workflow_id = db.execute("SELECT id FROM workflow_instance WHERE case_id = ?", (card_id,)).fetchone()["id"]
    request = CasePublishRequest(recipients=["reviewer", "owner", "owner"])

    def fail_task(**kwargs):
        raise RuntimeError("task write failed")

    with monkeypatch.context() as patch:
        patch.setattr(cases, "create_task", fail_task)
        with pytest.raises(RuntimeError, match="task write failed"):
            asyncio.run(cases.publish_case(card_id, request, USER))
    assert db.execute("SELECT status FROM diagnostic_case WHERE id = ?", (card_id,)).fetchone()["status"] == "DRAFT"
    assert db.execute("SELECT state FROM workflow_instance WHERE id = ?", (workflow_id,)).fetchone()["state"] == "DIAGNOSED"
    published = asyncio.run(cases.publish_case(card_id, request, USER))
    assert published["workflow_id"] == workflow_id
    assert published["task_count"] == 2
    assert asyncio.run(cases.publish_case(card_id, request, USER)) == published
    detail = db.execute("SELECT state FROM workflow_instance WHERE id = ?", (workflow_id,)).fetchone()
    assert detail["state"] == "FEEDBACK_PENDING"

    appeal = AppealCreate(appellant="owner", reason="复核该卡指标")
    asyncio.run(cases.create_appeal(card_id, appeal, USER))
    assert db.execute("SELECT COUNT(*) AS n FROM workflow_instance WHERE case_id = ?", (card_id,)).fetchone()["n"] == 1
    assert db.execute("SELECT workflow_id FROM task WHERE action = 'decide_appeal'").fetchone()["workflow_id"] == workflow_id


def test_case_counts_search_and_pagination_respect_visibility(db, monkeypatch):
    run_id = start_run()["run_id"]
    db.execute("ALTER TABLE diagnostic_case ADD COLUMN manual_color")
    db.execute("UPDATE diagnostic_case SET manual_color = 'GREEN' WHERE subject_id = 'a'")
    monkeypatch.setattr(cases, "can_view_case", lambda user, **attrs: (attrs["case_subject_id"] == "a", ""))

    all_cards = asyncio.run(cases.list_cases(run_id=run_id, q="a-r", size=1, user=USER))
    assert all_cards["total"] == 1
    assert all_cards["color_counts"] == {"GREEN": 0, "YELLOW": 0, "RED": 1, "BLACK": 0}
    assert all_cards["items"][0]["subject_id"] == "a"
    filtered = asyncio.run(cases.list_cases(run_id=run_id, color="GREEN", user=USER))
    assert filtered["total"] == 0
    assert filtered["color_counts"] == all_cards["color_counts"]
    mismatches = asyncio.run(cases.list_cases(run_id=run_id, mismatch=True, user=USER))
    assert mismatches["total"] == 1
    search_hidden = asyncio.run(cases.list_cases(run_id=run_id, q="b-b", user=USER))
    assert search_hidden["total"] == 0
