"""원장 기반 보고 (문서 04 §5, 문서 11 RUN-05, config/report_templates.md).

수치는 전부 SQL로 산출한다 — LLM은 이 결과에 해설만 붙인다(수치 환각 방지).
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from .budget import day_spent, month_spent, month_used_ratio
from .db import Ledger, iso


def metrics(ledger: Ledger, cfg: Any, days: int = 1) -> dict[str, Any]:
    since = iso(ledger.now() - timedelta(days=days))
    q = ledger.one
    status_counts = {r["status"]: r["n"] for r in ledger.query(
        "SELECT status, COUNT(*) AS n FROM tasks GROUP BY status")}
    gate_rows = ledger.query("SELECT gate, result, COUNT(*) AS n FROM review_results WHERE at>=? GROUP BY gate, result",
                             (since,))
    gates: dict[str, dict[str, int]] = {}
    for r in gate_rows:
        gates.setdefault(r["gate"], {})[r["result"]] = r["n"]
    return {
        "window_days": days,
        "generated_at": ledger.now_iso(),
        "tasks_by_status": status_counts,
        "tasks_created": q("SELECT COUNT(*) AS n FROM tasks WHERE created_at>=?", (since,))["n"],
        "published": q("SELECT COUNT(*) AS n FROM publications WHERE published_at>=?", (since,))["n"],
        "gates": gates,
        "approvals_pending": ledger.query(
            "SELECT approval_id, task_id, level, kind, summary, due_at, urgent FROM approvals"
            " WHERE status IN ('PENDING','ON_HOLD','PENDING_RATIFICATION') ORDER BY level DESC, due_at"),
        "approvals_auto_r1": q("SELECT COUNT(*) AS n FROM approvals WHERE level='R1' AND requested_at>=?",
                               (since,))["n"],
        "approvals_blocked": q("SELECT COUNT(*) AS n FROM approvals WHERE status='BLOCKED' AND requested_at>=?",
                               (since,))["n"],
        "approvals_quick_decisions": q(
            "SELECT COUNT(*) AS n FROM approvals WHERE decided_at>=? AND view_seconds IS NOT NULL AND view_seconds<10",
            (since,))["n"],
        "cost_krw_today": round(day_spent(ledger), 0),
        "cost_krw_month": round(month_spent(ledger), 0),
        "month_budget_used_ratio": round(month_used_ratio(ledger, cfg), 3),
        "incidents_open": ledger.query("SELECT incident_id, severity, title FROM incidents WHERE status='OPEN'"),
        "escalated": ledger.query("SELECT task_id, type FROM tasks WHERE status='ESCALATED'"),
        "opportunity_cards": q("SELECT COUNT(*) AS n FROM opportunity_cards WHERE created_at>=?", (since,))["n"],
        "kill_switch": ledger.kill_switch_on(),
        "job_runs": ledger.query("SELECT job_id, status, cost_krw, started_at FROM job_runs WHERE started_at>=?"
                                 " ORDER BY started_at", (since,)),
    }


def daily_report(ledger: Ledger, cfg: Any) -> str:
    m = metrics(ledger, cfg, days=1)
    lines = [
        f"# Daily Brief — {m['generated_at'][:10]}",
        "",
        "## 1. 결재 필요 (CEO)",
    ]
    if m["approvals_pending"]:
        for a in m["approvals_pending"]:
            urgent = " [긴급]" if a["urgent"] else ""
            lines.append(f"- [{a['level']}]{urgent} {a['approval_id']} ({a['task_id']}) {a['summary'] or ''}"
                         f" — 마감 {a['due_at'] or '-'}")
    else:
        lines.append("- 없음")
    lines += [
        "",
        "## 2. 핵심 수치 (원장 SQL 산출)",
        f"- 신규 업무 {m['tasks_created']}건 / 게시 {m['published']}건 / 기회 카드 {m['opportunity_cards']}건",
        f"- R1 자동결재 {m['approvals_auto_r1']}건 / 게이트 차단 {m['approvals_blocked']}건",
        f"- 비용: 오늘 {m['cost_krw_today']:,.0f}원, 이번 달 {m['cost_krw_month']:,.0f}원"
        f" (월 예산 사용률 {m['month_budget_used_ratio']:.0%})",
        "",
        "## 3. 게이트 결과",
    ]
    if m["gates"]:
        for gate, res in sorted(m["gates"].items()):
            lines.append(f"- {gate}: " + ", ".join(f"{k} {v}" for k, v in sorted(res.items())))
    else:
        lines.append("- 없음")
    lines += ["", "## 4. 이슈·사고"]
    issues = [f"- 사고 {i['incident_id']} [{i['severity']}] {i['title']}" for i in m["incidents_open"]]
    issues += [f"- 에스컬레이션 {t['task_id']} ({t['type']})" for t in m["escalated"]]
    if m["approvals_quick_decisions"]:
        issues.append(f"- 10초 미만 결재 {m['approvals_quick_decisions']}건 (형식적 결재 점검, 문서 05 F1)")
    if m["kill_switch"]:
        issues.append("- ⚠ 킬 스위치 ON — 모든 게시·지출 중지 상태")
    lines += issues or ["- 없음"]
    lines += ["", "## 5. 업무 상태 분포",
              "- " + ", ".join(f"{k} {v}" for k, v in sorted(m["tasks_by_status"].items())) or "- 없음"]
    return "\n".join(lines) + "\n"
