"""결재 규칙 엔진·결재함·게시 토큰 (문서 04 §4, 문서 11 APV-01~07).

- 판정: config/approval_matrix.yaml 규칙을 모두 평가하고 가장 높은 등급을 적용. 게이트 FAIL은 BLOCK.
- R0: 내부 업무 → 완료 / R1: 자동결재 / R2·R3: 결재함(PENDING_APPROVAL) / R4: 선조치 후 사후추인.
- 게시 토큰: 결재된 업무의 실행 시점에 엔진(코드)이 1회용·단기(기본 15분)로 발급. LLM은 발급 불가.
- 무응답 기본 동작(sweep): 게시 → 보류 후 48h 만료, 지출 → 자동반려, 전략 → 현행 유지, 리스크 → 조치 유지.
"""
from __future__ import annotations

import json
import secrets
from datetime import timedelta
from typing import Any, Callable

from .db import Ledger, iso, parse_iso
from .state_machine import create_task, get_task, transition

LEVEL_ORDER = {"R0": 0, "R1": 1, "R2": 2, "R3": 3, "R4": 4}
REQUIRED_GATES = ("QA", "ORIGINALITY", "COMPLIANCE")
DECISIONS = ("APPROVED", "CONDITIONAL", "REJECTED", "ON_HOLD")
LEGAL_ACCOUNT_ACTIONS = {"account_create", "contract_sign", "terms_accept", "payment_method",
                         "channel_delete", "affiliate_join", "personal_data_collection_start"}
STRATEGY_ACTIONS = {"monthly_goal_set", "kpi_change", "new_channel", "new_revenue_source",
                    "phase_transition", "brand_guide_change"}
AGENT_OPS_ACTIONS = {"agent_activate", "agent_dormant", "autonomy_upgrade", "model_major_change",
                     "prompt_major_change"}


class ApprovalError(ValueError):
    pass


# ── 규칙 술어: approval_matrix.yaml의 rule id → 판정 함수 ─────────────────
# YAML의 when 문자열은 사람이 읽는 명세, 아래 함수가 실행 명세. 둘의 id 집합이 같아야 한다(테스트로 강제).
def _p_gate_fail(c): return any(g["result"] == "FAIL" for g in c["gates"].values())
def _p_external(c): return c["is_external"]
def _p_unapproved_template(c):
    return (c["is_external"] or bool(c["template_version"])) and c["template_version"] not in c["approved_templates"]
def _p_new_cluster(c): return bool(c["topic_cluster"]) and c["topic_cluster"] not in c["established_clusters"]
def _p_cost_mid(c): return c["cost_krw"] > 10000
def _p_cost_high(c): return c["cost_krw"] > 50000 or c["month_budget_used_ratio"] > 0.9
def _p_ymyl(c): return c["is_ymyl"]
def _p_legal(c): return c["action"] in LEGAL_ACCOUNT_ACTIONS
def _p_bootstrap(c): return c["is_external"] and c["channel_publication_count"] < c["bootstrap_count"]
def _p_strategy(c): return c["action"] in STRATEGY_ACTIONS
def _p_agent_ops(c): return c["action"] in AGENT_OPS_ACTIONS
def _p_critical(c): return c["incident_severity"] == "critical"


RULE_PREDICATES: dict[str, Callable[[dict], bool]] = {
    "gate_fail_block": _p_gate_fail,
    "external_publication": _p_external,
    "unapproved_template": _p_unapproved_template,
    "new_topic_cluster": _p_new_cluster,
    "cost_mid": _p_cost_mid,
    "cost_high": _p_cost_high,
    "ymyl": _p_ymyl,
    "legal_account_actions": _p_legal,
    "bootstrap_first_30": _p_bootstrap,
    "strategy_change": _p_strategy,
    "agent_ops_change": _p_agent_ops,
    "critical_incident": _p_critical,
}


def latest_gates(ledger: Ledger, task_id: str) -> dict[str, dict[str, Any]]:
    rows = ledger.query("SELECT * FROM review_results WHERE task_id=? ORDER BY id", (task_id,))
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        out[r["gate"]] = r            # 마지막 결과가 유효
    return out


def build_context(ledger: Ledger, cfg: Any, task: dict[str, Any], *, cost_krw: float | None = None,
                  month_budget_used_ratio: float | None = None, incident_severity: str = "") -> dict:
    from .budget import month_used_ratio  # 순환 import 방지
    ap = cfg.runtime.get("approval", {})
    channel = task.get("channel") or ""
    pub_count = ledger.one(
        "SELECT COUNT(*) AS n FROM publications WHERE channel=?", (channel,)
    )["n"] if channel else 0
    return {
        "gates": latest_gates(ledger, task["task_id"]),
        "is_external": bool(task.get("is_external")),
        "template_version": task.get("template_version") or "",
        "approved_templates": set(ap.get("approved_templates", [])),
        "topic_cluster": task.get("topic_cluster") or "",
        "established_clusters": set(ap.get("established_clusters", [])),
        "cost_krw": float(task.get("budget_krw") or 0) if cost_krw is None else float(cost_krw),
        "month_budget_used_ratio": month_used_ratio(ledger, cfg) if month_budget_used_ratio is None
        else month_budget_used_ratio,
        "is_ymyl": bool(task.get("is_ymyl")),
        "action": task.get("action") or "",
        "channel_publication_count": pub_count,
        "bootstrap_count": int(ap.get("bootstrap_publication_count", 30)),
        "incident_severity": incident_severity,
    }


def evaluate(cfg: Any, ctx: dict) -> dict[str, Any]:
    """규칙 평가 → {'level': 'R0'..'R4'|'BLOCK', 'matched': [...], 'missing_gates': [...]}."""
    matched: list[str] = []
    level = "R0"
    for rule in cfg.approval_matrix["rules"]:
        pred = RULE_PREDICATES.get(rule["id"])
        if pred is None:
            raise ApprovalError(f"규칙 {rule['id']}의 실행 술어가 없음")
        if pred(ctx):
            matched.append(rule["id"])
            if rule["then"] == "BLOCK":
                return {"level": "BLOCK", "matched": matched, "missing_gates": []}
            if LEVEL_ORDER[rule["then"]] > LEVEL_ORDER[level]:
                level = rule["then"]
    missing: list[str] = []
    if ctx["is_external"]:
        # R1 이상 외부 게시물은 3개 게이트 모두 PASS여야 상신 가능(requires_all_gates_pass)
        missing = [g for g in REQUIRED_GATES if ctx["gates"].get(g, {}).get("result") != "PASS"]
        if missing:
            return {"level": "BLOCK", "matched": matched + ["gates_incomplete"], "missing_gates": missing}
    return {"level": level, "matched": matched, "missing_gates": missing}


def _kind(task: dict[str, Any], level: str) -> str:
    if level == "R4":
        return "risk_response"
    if task.get("is_external"):
        return "content_publication"
    if (task.get("action") or "") in STRATEGY_ACTIONS | AGENT_OPS_ACTIONS:
        return "strategy_change"
    if float(task.get("budget_krw") or 0) > 0 and (task.get("action") or "").startswith("spend"):
        return "spending"
    if (task.get("action") or "") in LEGAL_ACCOUNT_ACTIONS:
        return "spending"
    return "general"


def request_approval(ledger: Ledger, cfg: Any, task_id: str, requested_by: str, summary: str, *,
                     cost_krw: float | None = None, urgent: bool = False,
                     incident_severity: str = "") -> dict[str, Any]:
    task = get_task(ledger, task_id)
    if task["status"] == "SELF_CHECKED":
        transition(ledger, task_id, "IN_REVIEW", "engine", "approval_request")
        task = get_task(ledger, task_id)
    if task["status"] not in ("IN_REVIEW", "ON_HOLD"):
        raise ApprovalError(f"{task_id}: 상태 {task['status']}에서는 상신 불가(SELF_CHECKED/IN_REVIEW/ON_HOLD 필요)."
                            " 반려 건은 REVISION → IN_PROGRESS → SELF_CHECKED 후 재상신")

    prior_rejects = ledger.one(
        "SELECT COUNT(*) AS n FROM approvals WHERE task_id=? AND status='REJECTED'", (task_id,))["n"]
    max_resub = int(cfg.approval_matrix.get("max_resubmissions", 1))
    if prior_rejects > max_resub:
        raise ApprovalError(f"{task_id}: 재상신 한도({max_resub}회) 초과 — 기획 단계로 반환됨")

    ctx = build_context(ledger, cfg, task, cost_krw=cost_krw, incident_severity=incident_severity)
    result = evaluate(cfg, ctx)
    level = result["level"]
    approval_id = ledger.next_id("A", "approvals", "approval_id")
    now = ledger.now_iso()
    base = {"approval_id": approval_id, "task_id": task_id, "level": level,
            "matched_rules": result["matched"], "missing_gates": result["missing_gates"]}

    if level == "BLOCK":
        ledger.execute(
            "INSERT INTO approvals(approval_id,task_id,level,status,kind,matched_rules_json,summary,requested_by,requested_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (approval_id, task_id, "BLOCK", "BLOCKED", _kind(task, "R1"), json.dumps(result["matched"]),
             summary, requested_by, now))
        if task["status"] == "IN_REVIEW":
            transition(ledger, task_id, "REVISION", "approval_router", "게이트 FAIL/미완료 — 상신 불가")
        ledger.audit("approval_router", "approval.block", task_id, base)
        return {**base, "status": "BLOCKED", "task_status": get_task(ledger, task_id)["status"]}

    if task["status"] == "ON_HOLD":
        if level == "R0":
            raise ApprovalError(f"{task_id}: 보류 업무는 R0로 종결할 수 없음")
        transition(ledger, task_id, "PENDING_APPROVAL", "engine", "보류 건 재상신")

    def move(to: str, reason: str) -> None:
        if get_task(ledger, task_id)["status"] != to:
            transition(ledger, task_id, to, "approval_router", reason)

    kind = _kind(task, level)
    levels_cfg = cfg.approval_matrix["levels"]
    if level == "R0":
        status, due = "APPROVED", None
        move("DONE", "R0 내부 업무")
    elif level == "R1":
        status, due = "APPROVED", None
        move("APPROVED", "R1 자동결재(사전승인·후결)")
    elif level == "R4":
        status, due = "PENDING_RATIFICATION", ledger.add_hours(levels_cfg["R4"]["ratification_hours"])
        move("APPROVED", "R4 긴급 선조치 후보고")
    else:
        sla = levels_cfg[level].get("urgent_sla_hours" if (urgent and level == "R3") else "sla_hours", 24)
        status, due = "PENDING", ledger.add_hours(sla)
        move("PENDING_APPROVAL", f"{level} 결재 대기")

    overflow = False
    if level == "R3":
        day_start = ledger.now().replace(hour=0, minute=0, second=0, microsecond=0)
        n = ledger.one("SELECT COUNT(*) AS n FROM approvals WHERE level='R3' AND requested_at>=?",
                       (iso(day_start),))["n"]
        overflow = n >= int(cfg.approval_matrix.get("ceo_max_r3_per_day", 10))

    ledger.execute(
        "INSERT INTO approvals(approval_id,task_id,level,status,kind,matched_rules_json,summary,requested_by,"
        "requested_at,due_at,urgent,approver,decided_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (approval_id, task_id, level, status, kind, json.dumps(result["matched"]), summary, requested_by, now,
         due, int(urgent), "approval_router" if level in ("R0", "R1") else None,
         now if level in ("R0", "R1") else None))
    ledger.execute("UPDATE tasks SET approval_level=? WHERE task_id=?", (level, task_id))
    ledger.audit("approval_router", "approval.request", task_id, {**base, "status": status, "kind": kind})
    return {**base, "status": status, "kind": kind, "due_at": due, "r3_overflow": overflow,
            "task_status": get_task(ledger, task_id)["status"]}


def mark_viewed(ledger: Ledger, approval_id: str) -> None:
    ledger.execute("UPDATE approvals SET viewed_at=COALESCE(viewed_at, ?) WHERE approval_id=?",
                   (ledger.now_iso(), approval_id))


def decide(ledger: Ledger, cfg: Any, approval_id: str, decision: str, approver: str, *,
           reason_code: str = "", comment: str = "") -> dict[str, Any]:
    ap = ledger.one("SELECT * FROM approvals WHERE approval_id=?", (approval_id,))
    if not ap:
        raise ApprovalError(f"결재 없음: {approval_id}")
    decision = decision.upper()
    if decision not in DECISIONS:
        raise ApprovalError(f"결정 무효: {decision} (가능: {DECISIONS})")
    if ap["status"] not in ("PENDING", "ON_HOLD", "PENDING_RATIFICATION"):
        raise ApprovalError(f"{approval_id}: 이미 처리됨({ap['status']})")
    if decision == "REJECTED" and reason_code not in cfg.approval_matrix["reject_reason_codes"]:
        raise ApprovalError(f"반려 사유코드 필요: {cfg.approval_matrix['reject_reason_codes']}")
    if ap["requested_by"] == approver:
        raise ApprovalError("상신자와 결재자가 같을 수 없음(자기 결재 금지)")

    task_id = ap["task_id"]
    now = ledger.now()
    view_seconds = (now - parse_iso(ap["viewed_at"])).total_seconds() if ap["viewed_at"] else None
    task = get_task(ledger, task_id)

    if ap["status"] == "PENDING_RATIFICATION":
        # R4 사후추인: 승인이면 추인, 반려면 조치 철회 업무 생성
        new_status = "RATIFIED" if decision in ("APPROVED", "CONDITIONAL") else "REJECTED"
        if new_status == "REJECTED":
            create_task(ledger, type="incident.rollback", created_by="approval_router", priority="P0",
                        source="event", assignee="CEO.COS", acceptance_criteria=["R4 조치 철회 및 보고"],
                        inputs={"approval_id": approval_id, "task_id": task_id})
    elif decision in ("APPROVED", "CONDITIONAL"):
        new_status = decision
        if task["status"] == "ON_HOLD":
            transition(ledger, task_id, "PENDING_APPROVAL", approver, "보류 해제")
        transition(ledger, task_id, "APPROVED", approver, f"{ap['level']} {decision} {comment}".strip())
    elif decision == "REJECTED":
        new_status = "REJECTED"
        if task["status"] == "ON_HOLD":
            transition(ledger, task_id, "PENDING_APPROVAL", approver, "보류 해제")
        transition(ledger, task_id, "REJECTED", approver, f"{reason_code} {comment}".strip())
        rejects = ledger.one("SELECT COUNT(*) AS n FROM approvals WHERE task_id=? AND status='REJECTED'",
                             (task_id,))["n"] + 1
        if rejects > int(cfg.approval_matrix.get("max_resubmissions", 1)):
            transition(ledger, task_id, "CLOSED", "approval_router", "재상신 한도 초과 → 기획 단계로 반환")
    else:  # ON_HOLD
        new_status = "ON_HOLD"
        if task["status"] != "ON_HOLD":
            transition(ledger, task_id, "ON_HOLD", approver, comment or "CEO 보류")

    ledger.execute(
        "UPDATE approvals SET status=?, decided_at=?, approver=?, reason_code=?, comment=?, view_seconds=?"
        " WHERE approval_id=?",
        (new_status, iso(now), approver, reason_code or None, comment, view_seconds, approval_id))
    ledger.audit(approver, "approval.decide", task_id,
                 {"approval_id": approval_id, "decision": decision, "reason_code": reason_code,
                  "view_seconds": view_seconds})
    sop_task = _maybe_sop_revision(ledger, cfg, reason_code) if decision == "REJECTED" else None
    return {"approval_id": approval_id, "task_id": task_id, "status": new_status,
            "task_status": get_task(ledger, task_id)["status"], "view_seconds": view_seconds,
            "sop_revision_task": sop_task}


def _maybe_sop_revision(ledger: Ledger, cfg: Any, reason_code: str) -> str | None:
    """문서 04 §4.7: 동일 반려 사유 30일 내 3회 → SOP 개정 업무 자동 생성."""
    trig = cfg.approval_matrix.get("sop_revision_trigger", {})
    since = iso(ledger.now() - timedelta(days=int(trig.get("window_days", 30))))
    n = ledger.one("SELECT COUNT(*) AS n FROM approvals WHERE status='REJECTED' AND reason_code=? AND decided_at>=?",
                   (reason_code, since))["n"]
    if n < int(trig.get("same_reason_code_count", 3)):
        return None
    exists = ledger.one("SELECT task_id FROM tasks WHERE type='sop.revise' AND status NOT IN ('DONE','CLOSED')"
                        " AND inputs_json LIKE ?", (f'%"{reason_code}"%',))
    if exists:
        return None
    return create_task(ledger, type="sop.revise", created_by="approval_router", priority="P4", source="improvement",
                       assignee="KNW.SOP", inputs={"reason_code": reason_code, "count": n},
                       acceptance_criteria=[f"{reason_code} 반려 원인 분석", "SOP 개정안 PR(R2)"])


# ── 게시 토큰 ─────────────────────────────────────────────────────────
def issue_token(ledger: Ledger, cfg: Any, task_id: str, scope: str = "publish") -> str:
    """APPROVED 업무에 대해서만 1회용 토큰 발급(엔진 전용). 킬 스위치 ON이면 거부."""
    if ledger.kill_switch_on():
        raise ApprovalError("킬 스위치 ON — 토큰 발급 불가")
    task = get_task(ledger, task_id)
    if task["status"] != "APPROVED":
        raise ApprovalError(f"{task_id}: APPROVED 상태가 아님({task['status']})")
    ap = ledger.one("SELECT approval_id FROM approvals WHERE task_id=? AND status IN"
                    " ('APPROVED','CONDITIONAL','PENDING_RATIFICATION','RATIFIED') ORDER BY requested_at DESC LIMIT 1",
                    (task_id,))
    if not ap:
        raise ApprovalError(f"{task_id}: 유효한 결재 기록 없음")
    ttl = int(cfg.runtime.get("approval", {}).get("token_ttl_minutes", 15))
    token = "tok_" + secrets.token_urlsafe(24)
    ledger.execute("INSERT INTO tokens(token, task_id, approval_id, scope, issued_at, expires_at) VALUES (?,?,?,?,?,?)",
                   (token, task_id, ap["approval_id"], scope, ledger.now_iso(),
                    iso(ledger.now() + timedelta(minutes=ttl))))
    ledger.audit("engine", "token.issue", task_id, {"approval_id": ap["approval_id"], "scope": scope,
                                                    "token_hash": token[-6:]})
    return token


def check_token(ledger: Ledger, token: str, task_id: str, scope: str = "publish") -> str | None:
    """유효하면 None, 아니면 거부 사유."""
    if not token:
        return "결재 토큰 없음"
    row = ledger.one("SELECT * FROM tokens WHERE token=?", (token,))
    if not row:
        return "알 수 없는 토큰"
    if row["task_id"] != task_id:
        return "다른 업무의 토큰"
    if row["scope"] != scope:
        return "토큰 범위 불일치"
    if row["used_at"]:
        return "이미 사용·회수된 토큰"
    if parse_iso(row["expires_at"]) < ledger.now():
        return "만료된 토큰"
    return None


def consume_token(ledger: Ledger, token: str, task_id: str, scope: str = "publish") -> None:
    reason = check_token(ledger, token, task_id, scope)
    if reason:
        raise ApprovalError(reason)
    ledger.execute("UPDATE tokens SET used_at=? WHERE token=?", (ledger.now_iso(), token))
    ledger.audit("engine", "token.consume", task_id, {"token_hash": token[-6:]})


# ── 무응답 기본 동작 ──────────────────────────────────────────────────
def sweep(ledger: Ledger, cfg: Any) -> list[dict[str, Any]]:
    """SLA 경과 결재에 기본 동작 적용(문서 04 §4.5). cron으로 30분마다 실행."""
    now = ledger.now()
    defaults = cfg.approval_matrix["default_actions"]
    actions: list[dict[str, Any]] = []

    for ap in ledger.query("SELECT * FROM approvals WHERE status IN ('PENDING','PENDING_RATIFICATION')"
                           " AND due_at IS NOT NULL"):
        if parse_iso(ap["due_at"]) > now:
            continue
        task_id, kind = ap["task_id"], ap["kind"]
        if ap["status"] == "PENDING_RATIFICATION":
            new = "RATIFIED_DEFAULT"                       # risk_response: KEEP_R4_ACTION
        elif kind == "spending":
            new = "REJECTED"                               # AUTO_REJECT
            transition(ledger, task_id, "REJECTED", "sweep", "무응답 자동반려(지출)")
        elif kind == "strategy_change":
            new = "EXPIRED"                                # KEEP_CURRENT
            transition(ledger, task_id, "ON_HOLD", "sweep", "무응답 → 현행 유지")
            transition(ledger, task_id, "CLOSED", "sweep", "무응답 → 현행 유지")
        else:                                              # content_publication / general: ON_HOLD
            new = "ON_HOLD"
            transition(ledger, task_id, "ON_HOLD", "sweep", "무응답 → 보류")
            expire = defaults["content_publication"].get("expire_hours", 48)
            ledger.execute("UPDATE approvals SET due_at=? WHERE approval_id=?",
                           (iso(now + timedelta(hours=expire)), ap["approval_id"]))
        ledger.execute("UPDATE approvals SET status=?, decided_at=?, approver='default_action', reason_code=?"
                       " WHERE approval_id=?",
                       (new, iso(now), "R-TIMING" if new == "REJECTED" else None, ap["approval_id"]))
        ledger.audit("sweep", "approval.default_action", task_id, {"approval_id": ap["approval_id"], "to": new})
        actions.append({"approval_id": ap["approval_id"], "task_id": task_id, "to": new})

    # 보류 48시간 경과 → 만료
    for ap in ledger.query("SELECT * FROM approvals WHERE status='ON_HOLD' AND approver='default_action'"):
        if ap["due_at"] and parse_iso(ap["due_at"]) <= now:
            transition(ledger, ap["task_id"], "CLOSED", "sweep", "보류 48시간 경과 → 만료")
            ledger.execute("UPDATE approvals SET status='EXPIRED' WHERE approval_id=?", (ap["approval_id"],))
            ledger.audit("sweep", "approval.expire", ap["task_id"], {"approval_id": ap["approval_id"]})
            actions.append({"approval_id": ap["approval_id"], "task_id": ap["task_id"], "to": "EXPIRED"})
    return actions
