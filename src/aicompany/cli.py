"""aicompany CLI — 운영자·CEO 인터페이스 (문서 11 RUN-03, APV-04·07).

  aicompany init                         원장 DB 생성 + Agent 레지스트리 동기화
  aicompany sync-agents                  agents.yaml → DB 동기화
  aicompany agents [--phase N]           가동 서브에이전트 목록(모델·도구·스킬)
  aicompany run-job <job> [--dry-run] [--max-budget USD] [--force]
  aicompany approvals list               결재함
  aicompany approvals show <A-ID>        결재 요청서(열람 시각 기록 → 형식적 결재 탐지)
  aicompany approvals decide <A-ID> APPROVED|CONDITIONAL|REJECTED|ON_HOLD [--reason R-QUALITY] [--comment ..]
  aicompany approvals sweep              무응답 기본 동작 적용(cron 30분)
  aicompany kill-switch on|off|status [--reason ..]
  aicompany tasks list [--status S]
  aicompany tasks done <T-ID> --url URL  수동 게시(티스토리·네이버) 완료 기록
  aicompany report daily                 Daily Brief(원장 SQL)
  aicompany audit verify                 감사 해시 체인 검증
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import approval as ap
from .agents_factory import build_role_specs
from .config import Config
from .db import open_ledger
from .reports import daily_report
from .runner import run_job
from .state_machine import get_task, transition


def _print(obj: Any) -> None:
    if isinstance(obj, str):
        print(obj)
    else:
        print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aicompany", description="AI FIRST AGENCY 운영 CLI")
    p.add_argument("--root", help="저장소 루트(기본: AICOMPANY_HOME 또는 패키지 위치)")
    p.add_argument("--actor", default="CEO", help="CLI 사용자 ID(결재자). 기본 CEO")
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init")
    sp.add_parser("sync-agents")
    a = sp.add_parser("agents")
    a.add_argument("--phase", type=int)
    r = sp.add_parser("run-job")
    r.add_argument("job")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--max-budget", type=float)
    r.add_argument("--force", action="store_true")
    r.add_argument("--verbose", action="store_true")
    apv = sp.add_parser("approvals")
    asp = apv.add_subparsers(dest="sub", required=True)
    asp.add_parser("list")
    sh = asp.add_parser("show")
    sh.add_argument("approval_id")
    d = asp.add_parser("decide")
    d.add_argument("approval_id")
    d.add_argument("decision", type=str.upper, choices=list(ap.DECISIONS))
    d.add_argument("--reason", default="")
    d.add_argument("--comment", default="")
    asp.add_parser("sweep")
    k = sp.add_parser("kill-switch")
    k.add_argument("state", choices=["on", "off", "status"])
    k.add_argument("--reason", default="")
    t = sp.add_parser("tasks")
    tsp = t.add_subparsers(dest="sub", required=True)
    tl = tsp.add_parser("list")
    tl.add_argument("--status", default="")
    td = tsp.add_parser("done")
    td.add_argument("task_id")
    td.add_argument("--url", required=True)
    rp = sp.add_parser("report")
    rp.add_argument("kind", choices=["daily"])
    au = sp.add_parser("audit")
    au.add_argument("sub", choices=["verify"])
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.load(args.root)
    ledger = open_ledger(cfg)
    actor = args.actor

    if args.cmd == "init":
        n = ledger.sync_agents(cfg)
        _print({"db": str(cfg.db_path), "agents": n, "phase": cfg.current_phase,
                "active": len(cfg.active_agents())})
    elif args.cmd == "sync-agents":
        _print({"synced": ledger.sync_agents(cfg)})
    elif args.cmd == "agents":
        specs = build_role_specs(cfg, args.phase, include_orchestrator=True)
        _print([{"id": s.agent_id, "subagent": s.name, "model": s.model, "skills": s.skills,
                 "untrusted_input": s.untrusted, "tools": s.tools} for s in specs.values()])
    elif args.cmd == "run-job":
        on_msg = (lambda m: print(type(m).__name__, str(m)[:300], file=sys.stderr)) if args.verbose else None
        res = run_job(cfg, ledger, args.job, dry_run=args.dry_run, max_budget_usd=args.max_budget,
                      force=args.force, on_message=on_msg)
        _print(res)
        return 0 if res["status"] in ("SUCCESS", "DRY_RUN", "SKIPPED") else 1
    elif args.cmd == "approvals":
        if args.sub == "list":
            _print(ledger.query("SELECT approval_id, task_id, level, status, kind, summary, due_at, urgent"
                                " FROM approvals WHERE status IN ('PENDING','ON_HOLD','PENDING_RATIFICATION')"
                                " ORDER BY level DESC, due_at"))
        elif args.sub == "show":
            row = ledger.one("SELECT * FROM approvals WHERE approval_id=?", (args.approval_id,))
            if not row:
                _print(f"결재 없음: {args.approval_id}")
                return 1
            ap.mark_viewed(ledger, args.approval_id)
            task = get_task(ledger, row["task_id"])
            gates = ap.latest_gates(ledger, row["task_id"])
            _print("\n".join([
                f"[{row['level']}] 결재 요청 {row['approval_id']}   마감: {row['due_at']}   "
                f"긴급도: {'긴급' if row['urgent'] else '보통'}",
                f"업무: {task['task_id']} ({task['type']}, {task['priority']}) 상태 {task['status']}",
                f"판정 규칙: {', '.join(json.loads(row['matched_rules_json'] or '[]'))}",
                f"요약:\n{row['summary']}",
                "검토: " + "  ".join(f"{g} {'✅' if r['result'] == 'PASS' else '❌'}" for g, r in gates.items()),
                f"선택: aicompany approvals decide {row['approval_id']} APPROVED|CONDITIONAL|REJECTED|ON_HOLD",
            ]))
        elif args.sub == "decide":
            _print(ap.decide(ledger, cfg, args.approval_id, args.decision, actor,
                             reason_code=args.reason, comment=args.comment))
        elif args.sub == "sweep":
            _print(ap.sweep(ledger, cfg))
    elif args.cmd == "kill-switch":
        if args.state == "status":
            _print({"kill_switch": "on" if ledger.kill_switch_on() else "off",
                    "spend_frozen": ledger.spend_frozen()})
        else:
            if args.state == "off" and actor != "CEO":
                _print("킬 스위치 해제는 CEO만 가능")
                return 1
            ledger.set_kill_switch(args.state == "on", actor, args.reason)
            if args.state == "off":
                ledger.set_setting("spend_frozen", "off", actor)
            _print({"kill_switch": args.state})
    elif args.cmd == "tasks":
        if args.sub == "list":
            sql = "SELECT task_id, type, priority, status, assignee, updated_at FROM tasks"
            rows = ledger.query(sql + " WHERE status=? ORDER BY updated_at DESC", (args.status,)) if args.status \
                else ledger.query(sql + " ORDER BY updated_at DESC LIMIT 100")
            _print(rows)
        elif args.sub == "done":
            task = get_task(ledger, args.task_id)
            if task["status"] != "APPROVED":
                _print(f"APPROVED 상태가 아님: {task['status']}")
                return 1
            transition(ledger, args.task_id, "EXECUTING", actor, "manual publish")
            ledger.execute("INSERT INTO publications(task_id, channel, location, token, published_at)"
                           " VALUES (?,?,?,?,?)", (args.task_id, task.get("channel") or "manual", args.url,
                                                   "manual", ledger.now_iso()))
            transition(ledger, args.task_id, "DONE", actor, f"published:{args.url}")
            _print({"task_id": args.task_id, "status": "DONE"})
    elif args.cmd == "report":
        _print(daily_report(ledger, cfg))
    elif args.cmd == "audit":
        broken = ledger.verify_audit_chain()
        _print({"audit_chain": "OK" if broken is None else f"BROKEN at id {broken}"})
        return 0 if broken is None else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
