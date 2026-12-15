"""결재 규칙 엔진 테스트 (QA-01, APV-01~07)"""
import pytest

from aicompany import approval as ap
from aicompany.state_machine import create_task, get_task, transition


def _ready_for_review(ledger, **kw):
    args = dict(type="blog.write", created_by="PLAN.CONTENT", assignee="BLOG.WRITER",
                acceptance_criteria=["ok"], is_external=True, channel="blog_main",
                template_version="blog.write@v1")
    args.update(kw)
    t = create_task(ledger, **args)
    transition(ledger, t, "IN_PROGRESS", "BLOG.WRITER")
    transition(ledger, t, "SELF_CHECKED", "BLOG.WRITER")
    return t


def _gates(ledger, t, result="PASS"):
    for g in ap.REQUIRED_GATES:
        ledger.execute("INSERT INTO review_results(task_id, gate, result, at) VALUES (?,?,?,?)",
                       (t, g, result, ledger.now_iso()))


def _publish_many(ledger, n, channel="blog_main"):
    for _ in range(n):
        ledger.execute("INSERT INTO publications(task_id, channel, published_at) VALUES ('x',?,?)",
                       (channel, ledger.now_iso()))


def test_rule_ids_match_yaml(cfg):
    assert {r["id"] for r in cfg.approval_matrix["rules"]} == set(ap.RULE_PREDICATES)


def test_missing_gates_block(cfg, ledger):
    t = _ready_for_review(ledger)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    assert r["level"] == "BLOCK" and set(r["missing_gates"]) == set(ap.REQUIRED_GATES)
    assert get_task(ledger, t)["status"] == "REVISION"


def test_gate_fail_block(cfg, ledger):
    t = _ready_for_review(ledger)
    _gates(ledger, t, "FAIL")
    assert ap.request_approval(ledger, cfg, t, "CEO.COS", "s")["level"] == "BLOCK"


def test_bootstrap_is_r3(cfg, ledger):
    t = _ready_for_review(ledger)
    _gates(ledger, t)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    assert r["level"] == "R3" and "bootstrap_first_30" in r["matched_rules"]
    assert get_task(ledger, t)["status"] == "PENDING_APPROVAL"


def test_r1_after_bootstrap(cfg, ledger):
    _publish_many(ledger, 30)
    t = _ready_for_review(ledger)
    _gates(ledger, t)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    assert r["level"] == "R1" and r["status"] == "APPROVED"
    assert get_task(ledger, t)["status"] == "APPROVED"


def test_ymyl_and_new_cluster(cfg, ledger):
    _publish_many(ledger, 30)
    t = _ready_for_review(ledger, topic_cluster="새클러스터")
    _gates(ledger, t)
    assert ap.request_approval(ledger, cfg, t, "CEO.COS", "s")["level"] == "R2"
    t2 = _ready_for_review(ledger, is_ymyl=True)
    _gates(ledger, t2)
    assert ap.request_approval(ledger, cfg, t2, "CEO.COS", "s")["level"] == "R3"


def test_internal_r0_and_strategy_r3(cfg, ledger):
    t = create_task(ledger, type="research.trend", created_by="PMO.TASK", assignee="RES.TREND.GOOGLE",
                    acceptance_criteria=["카드 5장"])
    transition(ledger, t, "IN_PROGRESS", "w")
    transition(ledger, t, "SELF_CHECKED", "w")
    r = ap.request_approval(ledger, cfg, t, "RES.TREND.GOOGLE", "s")
    assert r["level"] == "R0" and get_task(ledger, t)["status"] == "DONE"
    t2 = create_task(ledger, type="plan.goal", created_by="CEO.GOAL", assignee="CEO.GOAL",
                     acceptance_criteria=["x"], action="monthly_goal_set")
    transition(ledger, t2, "IN_PROGRESS", "w")
    transition(ledger, t2, "SELF_CHECKED", "w")
    assert ap.request_approval(ledger, cfg, t2, "CEO.GOAL", "s")["level"] == "R3"


def test_cost_rules(cfg, ledger):
    ctx = dict(gates={}, is_external=False, template_version="", approved_templates=set(), topic_cluster="",
               established_clusters=set(), cost_krw=20000, month_budget_used_ratio=0.1, is_ymyl=False, action="",
               channel_publication_count=0, bootstrap_count=30, incident_severity="")
    assert ap.evaluate(cfg, ctx)["level"] == "R2"
    assert ap.evaluate(cfg, {**ctx, "cost_krw": 60000})["level"] == "R3"
    assert ap.evaluate(cfg, {**ctx, "cost_krw": 0, "month_budget_used_ratio": 0.95})["level"] == "R3"
    assert ap.evaluate(cfg, {**ctx, "cost_krw": 0, "incident_severity": "critical"})["level"] == "R4"


def test_decide_approve_and_token(cfg, ledger, clock):
    t = _ready_for_review(ledger)
    _gates(ledger, t)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    ap.mark_viewed(ledger, r["approval_id"])
    clock.advance(seconds=45)
    d = ap.decide(ledger, cfg, r["approval_id"], "approve" if False else "APPROVED", "CEO")
    assert d["task_status"] == "APPROVED" and d["view_seconds"] == 45
    tok = ap.issue_token(ledger, cfg, t)
    assert ap.check_token(ledger, tok, t) is None
    assert ap.check_token(ledger, tok, "T-OTHER") == "다른 업무의 토큰"
    ap.consume_token(ledger, tok, t)
    assert "사용" in ap.check_token(ledger, tok, t)
    tok2 = ap.issue_token(ledger, cfg, t)
    clock.advance(minutes=16)
    assert ap.check_token(ledger, tok2, t) == "만료된 토큰"


def test_token_requires_approved_and_no_kill_switch(cfg, ledger):
    t = _ready_for_review(ledger)
    with pytest.raises(ap.ApprovalError):
        ap.issue_token(ledger, cfg, t)
    _publish_many(ledger, 30)
    _gates(ledger, t)
    ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    ledger.set_kill_switch(True, "CEO")
    with pytest.raises(ap.ApprovalError):
        ap.issue_token(ledger, cfg, t)


def test_reject_requires_code_and_no_self_approval(cfg, ledger):
    t = _ready_for_review(ledger)
    _gates(ledger, t)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    with pytest.raises(ap.ApprovalError):
        ap.decide(ledger, cfg, r["approval_id"], "REJECTED", "CEO")
    with pytest.raises(ap.ApprovalError):
        ap.decide(ledger, cfg, r["approval_id"], "APPROVED", "CEO.COS")
    d = ap.decide(ledger, cfg, r["approval_id"], "REJECTED", "CEO", reason_code="R-QUALITY")
    assert d["task_status"] == "REJECTED"


def test_second_rejection_closes(cfg, ledger):
    t = _ready_for_review(ledger)
    _gates(ledger, t)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
    ap.decide(ledger, cfg, r["approval_id"], "REJECTED", "CEO", reason_code="R-QUALITY")
    transition(ledger, t, "REVISION", "BLOG.WRITER", by_agent=True)
    transition(ledger, t, "IN_PROGRESS", "BLOG.WRITER", by_agent=True)
    transition(ledger, t, "SELF_CHECKED", "BLOG.WRITER", by_agent=True)
    r2 = ap.request_approval(ledger, cfg, t, "CEO.COS", "s2")
    d2 = ap.decide(ledger, cfg, r2["approval_id"], "REJECTED", "CEO", reason_code="R-QUALITY")
    assert d2["task_status"] == "CLOSED"


def test_sop_revision_after_three_same_reasons(cfg, ledger):
    created = None
    for i in range(3):
        t = _ready_for_review(ledger)
        _gates(ledger, t)
        r = ap.request_approval(ledger, cfg, t, "CEO.COS", "s")
        created = ap.decide(ledger, cfg, r["approval_id"], "REJECTED", "CEO", reason_code="R-STRATEGY")["sop_revision_task"]
    assert created and get_task(ledger, created)["assignee"] == "KNW.SOP"


def test_sweep_default_actions(cfg, ledger, clock):
    t = _ready_for_review(ledger)
    _gates(ledger, t)
    r = ap.request_approval(ledger, cfg, t, "CEO.COS", "content")
    t2 = create_task(ledger, type="spend.request", created_by="CEO.COS", assignee="CEO.COS",
                     acceptance_criteria=["x"], action="spend_tool", budget_krw=20000)
    transition(ledger, t2, "IN_PROGRESS", "w")
    transition(ledger, t2, "SELF_CHECKED", "w")
    r2 = ap.request_approval(ledger, cfg, t2, "CEO.COS", "spend")
    assert r2["level"] == "R2" and r2["kind"] == "spending"
    clock.advance(hours=25)
    acts = {a["approval_id"]: a["to"] for a in ap.sweep(ledger, cfg)}
    assert acts[r["approval_id"]] == "ON_HOLD" and acts[r2["approval_id"]] == "REJECTED"
    assert get_task(ledger, t)["status"] == "ON_HOLD"
    clock.advance(hours=49)
    acts = {a["approval_id"]: a["to"] for a in ap.sweep(ledger, cfg)}
    assert acts[r["approval_id"]] == "EXPIRED" and get_task(ledger, t)["status"] == "CLOSED"
