"""생성 → 작성 → 규칙 게이트 → 검수 → 결재 → 토큰 → 게시 전체 흐름(도구 직접 호출). (QA-01, TOL-01~19, TSK-03, GAT-08·09)"""
import pytest

from aicompany import approval as ap
from aicompany.state_machine import get_task
from aicompany.tools import CompanyTools, ToolError


@pytest.fixture
def tools(cfg, ledger, tmp_path):
    cfg.runtime["var_dir"] = str(tmp_path / "var")
    return CompanyTools(cfg, ledger)


def _write(tools, good_post, **kw):
    t = tools.task_create("CEO.COS", "blog.write", ["H2≥3", "출처≥2"], is_external=True, channel="blog_main",
                          template_version="blog.write@v1")
    tid = t["task_id"]
    assert t["assignee"] == "BLOG.WRITER"
    tools.task_request_transition("BLOG.WRITER", tid, "IN_PROGRESS")
    art = tools.artifact_save("BLOG.WRITER", tid, "blog", good_post["title"], kw.get("body", good_post["body"]),
                              sources=good_post["sources"], images=good_post["images"], has_affiliate=True)
    tools.task_request_transition("BLOG.WRITER", tid, "SELF_CHECKED")
    return tid, art["artifact_id"]


def _review_all(tools, tid, aid, result="PASS"):
    for gate, reviewer in (("QA", "GOV.QA"), ("ORIGINALITY", "GOV.ORIGINALITY"), ("COMPLIANCE", "GOV.COMPLIANCE")):
        tools.review_record(reviewer, tid, aid, gate, result, reasons=None if result == "PASS" else ["x"])


def test_full_flow_r3_then_publish(cfg, ledger, tools, good_post, clock):
    tid, aid = _write(tools, good_post)
    g = tools.gate_run_rules("GOV.COMPLIANCE", aid)
    assert g["all_pass"], g
    _review_all(tools, tid, aid)
    r = tools.approval_request("CEO.COS", tid, "제목: 테스트")
    assert r["level"] == "R3" and r["status"] == "PENDING"      # 채널 첫 30건 = R3
    assert list((cfg.var_dir / "outbox").glob("*.md"))
    ap.decide(ledger, cfg, r["approval_id"], "APPROVED", "CEO")
    token = ap.issue_token(ledger, cfg, tid)
    out = tools.publish_content("BLOG.PUBLISHER", tid, token)
    assert out["status"] == "DONE" and get_task(ledger, tid)["status"] == "DONE"
    with pytest.raises(ap.ApprovalError):
        ap.consume_token(ledger, token, tid)                      # 1회용


def test_reviewer_cannot_override_rule_fail(cfg, ledger, tools, good_post):
    body = good_post["body"].replace("이 글은 AI 활용 도구의 도움을 받아 작성되었으며, 사실관계는 게시 전 검수를 거쳤습니다.", "")
    tid, aid = _write(tools, good_post, body=body)
    assert not tools.gate_run_rules("GOV.COMPLIANCE", aid)["all_pass"]
    with pytest.raises(ToolError, match="뒤집을 수 없음"):
        tools.review_record("GOV.COMPLIANCE", tid, aid, "COMPLIANCE", "PASS")


def test_review_rules_required_and_role_bound(cfg, ledger, tools, good_post):
    tid, aid = _write(tools, good_post)
    with pytest.raises(ToolError, match="먼저 실행"):
        tools.review_record("GOV.QA", tid, aid, "QA", "PASS")
    tools.gate_run_rules("GOV.QA", aid)
    with pytest.raises(ToolError, match="GOV.QA만"):
        tools.review_record("GOV.COMPLIANCE", tid, aid, "QA", "PASS")
    with pytest.raises(ToolError, match="reasons"):
        tools.review_record("GOV.QA", tid, aid, "QA", "FAIL")


def test_same_model_review_rejected(cfg, ledger, tools, good_post):
    cfg.runtime["models"]["overrides"]["GOV.QA"] = "sonnet"
    tid, aid = _write(tools, good_post)
    tools.gate_run_rules("GOV.QA", aid)
    with pytest.raises(ToolError, match="작성 모델과 검수 모델"):
        tools.review_record("GOV.QA", tid, aid, "QA", "PASS")


def test_non_owner_cannot_save_or_transition(cfg, ledger, tools, good_post):
    t = tools.task_create("CEO.COS", "blog.write", ["x"])
    with pytest.raises(ToolError):
        tools.task_request_transition("RES.TREND.YT", t["task_id"], "IN_PROGRESS")
    tools.task_request_transition("BLOG.WRITER", t["task_id"], "IN_PROGRESS")
    with pytest.raises(ToolError):
        tools.artifact_save("TRF.SEO", t["task_id"], "blog", "t", "b")


def test_publish_requires_approved(cfg, ledger, tools, good_post):
    tid, _ = _write(tools, good_post)
    with pytest.raises(ToolError, match="APPROVED"):
        tools.publish_content("BLOG.PUBLISHER", tid, "tok_fake")


def test_opportunity_dedupe_and_list(tools):
    assert tools.opportunity_card_save("RES.KW.VOLUME", "밥솥", "1인 가구 밥솥", "serp", 75)["saved"]
    assert not tools.opportunity_card_save("RES.KW.LONGTAIL", "밥솥2", "1인가구 밥솥", "serp", 70)["saved"]
    assert len(tools.opportunity_card_list()["cards"]) == 1


def test_incident_budget_stop_media(cfg, ledger, tools):
    inc = tools.incident_open("GOV.SECURITY", "critical", "키 노출 의심", "로그")
    assert inc["task_id"]
    t = tools.task_create("CEO.COS", "blog.write", ["x"])
    m = tools.media_generate("BLOG.WRITER", t["task_id"], "image", "밥솥 사진")
    assert m["cost_krw"] == 300
    tools.budget_stop("GOV.FINOPS", "폭주")
    with pytest.raises(ToolError, match="동결"):
        tools.media_generate("BLOG.WRITER", t["task_id"], "image", "x")


def test_change_request_and_notes(tools):
    assert tools.change_request("KNW.SOP", "git_pr", "SOP 개정", "R-QUALITY 3회")["task_id"]
    assert tools.record_note("PMO.KPI", "scorecard", "ok")["note_id"]
    with pytest.raises(ToolError):
        tools.change_request("KNW.SOP", "bogus", "t", "d")


def test_inactive_phase_assignee_rejected(tools):
    with pytest.raises(ToolError, match="Phase"):
        tools.task_create("CEO.COS", "tistory.write", ["x"])
