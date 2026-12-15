"""잡 실행기 — daily_workflow.yaml 잡 1개 = Agent SDK query() 1회 (문서 11 RUN-01·02, BUD-01·03).

흐름: 사전 확인(Phase·의존 잡·킬 스위치·예산) → 게시 잡이면 토큰 발급(엔진) → 옵션 구성
      (서브에이전트·MCP 도구·훅·스킬·예산) → query() → ResultMessage 비용 기록 → job_runs 기록.
dry_run=True면 API를 호출하지 않고 구성만 검증·요약한다.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from . import approval as ap
from .agents_factory import (ORCHESTRATOR_ID, build_agent_definitions, build_role_specs, orchestrator_tools,
                             subagent_name)
from .budget import job_budget_usd, usd_to_krw
from .db import Ledger, iso
from .hooks import GovernanceHooks
from .tools import CompanyTools, build_server

# 잡 정의에 agents가 없거나 보조 역할이 필요한 잡의 서브에이전트 구성
JOB_EXTRA_AGENTS: dict[str, list[str]] = {
    "planning": ["PMO.TASK", "PMO.SCHEDULE"],
    "production": ["CONT.DIRECTOR", "BLOG.TOPIC", "BLOG.WRITER", "BLOG.OPTIMIZER", "TIS.WRITER", "TIS.IMAGE",
                   "SH.SCRIPT", "SH.VIDEO", "GOV.QA", "GOV.ORIGINALITY", "GOV.COMPLIANCE", "OPS.RELIABILITY"],
    "review_gates": ["GOV.QA", "GOV.ORIGINALITY", "GOV.COMPLIANCE"],
    "approval": ["CEO.APPROVAL"],
    "ceo_brief": ["ANA.REVENUE", "ANA.TRAFFIC"],
}
EXTERNAL_EFFECT_JOBS = {"publish", "distribution", "affiliate"}

JOB_GUIDE: dict[str, str] = {
    "research": "각 리서치 서브에이전트에게 오늘의 트렌드·키워드 조사를 위임하고, 각자 /opportunity-card 절차로 "
                "기회 카드를 opportunity_card_save로 저장하게 하라. 중복은 도구가 걸러낸다.",
    "planning": "opportunity_card_list로 카드를 보고 PLAN.CONTENT에게 오늘 생산 계획(/daily-planning)을 위임하라. "
                "확정된 콘텐츠는 task_create(type=blog.write, is_external=true, channel=blog_main, "
                "template_version=blog.write@v1, acceptance_criteria 포함)로 원장에 등록한다.",
    "production": "task_list(status=ASSIGNED)로 생산 업무를 찾아 업무마다: ① 작성 서브에이전트에게 task_id를 넘겨 "
                  "IN_PROGRESS→artifact_save→SELF_CHECKED ② gate_run_rules ③ QA·ORIGINALITY·COMPLIANCE 서브에이전트가 "
                  "각각 review_record ④ 모두 PASS면 approval_request(30초 판단용 요약). FAIL이면 수정 지시(최대 2회).",
    "review_gates": "IN_REVIEW/SELF_CHECKED 업무의 최신 산출물에 대해 3개 게이트 검수를 병렬로 위임하라.",
    "approval": "SELF_CHECKED/IN_REVIEW 업무 중 게이트가 모두 기록된 건을 approval_request로 상신하라.",
    "publish": "아래 '게시 토큰' 목록의 업무만 게시 서브에이전트에게 task_id와 토큰을 넘겨 publish_content로 게시하게 하라. "
               "목록에 없는 업무는 게시하지 마라. 티스토리 채널은 package_export.",
    "ceo_brief": "report_metrics 수치만 사용해 CEO.BRIEFING에게 /daily-brief를 위임하고 notify_ceo로 보내라.",
    "brief_draft": "report_metrics로 초안 Daily Brief를 만들어 record_note(kind=report)로 남겨라.",
    "data_close": "전일 비용·수익 데이터를 집계하라(report_metrics). 누락 소스가 있으면 record_note로 '추정치' 표시.",
    "kpi": "PMO.KPI에게 역할별 스코어카드(record_note kind=scorecard), PMO.RISK에게 이상 징후 점검을 위임하라.",
    "measure": "게시 후 D+1/D+7/D+30 성과 수집 대상 업무를 찾아 수치를 record_note로 남겨라.",
    "reflection_backup": "오늘의 반려·실패 사례에서 교훈을 record_note(kind=knowledge_base)로 남겨라.",
    "weekly_review": "지난 7일 report_metrics(days=7)로 주간 보고를 만들고 다음 주 계획을 approval_request(R3)로 올려라.",
    "distribution": "DONE 상태 게시물의 색인 요청·SNS 배포 계획을 record_note로 남겨라.",
    "affiliate": "제휴 링크 유효성과 대가성 문구를 점검하라.",
}


@dataclass
class JobPlan:
    job_id: str
    run_id: str
    prompt: str
    agent_ids: list[str]
    budget_usd: float
    tokens: dict[str, str] = field(default_factory=dict)
    skipped: str = ""


def _job_agents(cfg: Any, job: dict[str, Any]) -> list[str]:
    ids = list(job.get("agents", [])) + ([job["agent"]] if job.get("agent") else [])
    ids += JOB_EXTRA_AGENTS.get(job["id"], [])
    active = {a["id"] for a in cfg.active_agents()}
    out: list[str] = []
    for i in ids:
        if i in active and i != ORCHESTRATOR_ID and i not in out:
            out.append(i)
    return out


def _deps_done_today(ledger: Ledger, job: dict[str, Any]) -> list[str]:
    day = iso(ledger.now().replace(hour=0, minute=0, second=0, microsecond=0))
    missing = []
    for dep in job.get("depends_on", []):
        ok = ledger.one("SELECT 1 FROM job_runs WHERE job_id=? AND status='SUCCESS' AND started_at>=? AND dry_run=0",
                        (dep, day))
        if not ok:
            missing.append(dep)
    return missing


def plan_job(cfg: Any, ledger: Ledger, job_id: str, *, max_budget_usd: float | None = None,
             force: bool = False, issue_tokens: bool = True) -> JobPlan:
    job = cfg.job(job_id)
    run_id = ledger.next_id("RUN", "job_runs", "run_id")
    plan = JobPlan(job_id, run_id, "", _job_agents(cfg, job), 0.0)
    if int(job.get("phase", 1)) > cfg.current_phase:
        plan.skipped = f"Phase {job.get('phase')} 잡(현재 Phase {cfg.current_phase})"
        return plan
    if ledger.kill_switch_on() and job_id in EXTERNAL_EFFECT_JOBS:
        plan.skipped = "킬 스위치 ON — 외부 효과 잡 중지"
        return plan
    missing = _deps_done_today(ledger, job)
    if missing and not force:
        plan.skipped = f"선행 잡 미완료: {', '.join(missing)} (--force로 무시)"
        return plan
    plan.budget_usd = job_budget_usd(ledger, cfg, job, max_budget_usd)
    if plan.budget_usd <= 0:
        plan.skipped = "예산 소진(일/월) — FinOps 확인 필요"
        return plan
    if job_id == "publish" and issue_tokens:
        for t in ledger.query("SELECT task_id FROM tasks WHERE status='APPROVED' AND is_external=1"
                              " ORDER BY priority LIMIT 20"):
            plan.tokens[t["task_id"]] = ap.issue_token(ledger, cfg, t["task_id"])
    plan.prompt = build_job_prompt(cfg, ledger, job, plan)
    return plan


def build_job_prompt(cfg: Any, ledger: Ledger, job: dict[str, Any], plan: JobPlan) -> str:
    names = [f"- {subagent_name(a)} ({a})" for a in plan.agent_ids]
    lines = [
        f"# 잡 실행: {job['id']} (run {plan.run_id})",
        f"현재 시각(UTC): {ledger.now_iso()} / 운영 Phase {cfg.current_phase} / 잡 예산 ${plan.budget_usd}",
        "",
        "## 지시",
        JOB_GUIDE.get(job["id"], "잡 정의에 따라 서브에이전트에게 위임하고 결과를 원장에 기록하라."),
        "",
        "## 사용할 서브에이전트",
        *(names or ["- (없음: 직접 도구로 처리)"]),
        "",
        "## 잡 정의(원본)",
        "```yaml",
        *[f"{k}: {v}" for k, v in job.items() if k not in ("id",)],
        "```",
    ]
    if plan.tokens:
        lines += ["", "## 게시 토큰 (엔진 발급, 1회용·15분)", *[f"- {t}: {tok}" for t, tok in plan.tokens.items()]]
    lines += ["", "끝나면 처리 결과(업무 ID별 상태)와 CEO 결재가 필요한 항목을 5줄 이내로 요약하라."]
    return "\n".join(lines)


def orchestrator_prompt(cfg: Any) -> str:
    p = cfg.root / "agents" / "prompts" / "_orchestrator.md"
    return p.read_text(encoding="utf-8") if p.exists() else "너는 AI 회사의 Chief of Staff 오케스트레이터다."


def build_options(cfg: Any, ledger: Ledger, plan: JobPlan, *, tools: CompanyTools | None = None,
                  hooks: GovernanceHooks | None = None) -> Any:
    from claude_agent_sdk import ClaudeAgentOptions

    tools = tools or CompanyTools(cfg, ledger, run_id=plan.run_id)
    hooks = hooks or GovernanceHooks(cfg, ledger, run_id=plan.run_id)
    specs = build_role_specs(cfg)
    main_tools = orchestrator_tools(cfg)
    allowed = set(main_tools)
    for aid in plan.agent_ids:
        allowed |= set(specs[aid].tools)
    sub = cfg.runtime.get("subagents", {})
    models = cfg.runtime["models"]
    skills = sorted({s for aid in [ORCHESTRATOR_ID, *plan.agent_ids] for s in cfg.skills_for(aid)})
    return ClaudeAgentOptions(
        system_prompt=orchestrator_prompt(cfg),
        agents=build_agent_definitions(cfg, only=plan.agent_ids),
        mcp_servers={cfg.mcp_server_name: build_server(tools)},
        hooks=hooks.matchers(),
        tools=main_tools,
        allowed_tools=sorted(allowed),
        disallowed_tools=sorted(set(cfg.tool_class("forbidden_builtin")) | {"Agent(fork)"}),
        permission_mode="dontAsk",
        setting_sources=["project"],
        skills=skills,
        model=models["orchestrator"],
        fallback_model=models.get("fallback_model"),
        max_budget_usd=plan.budget_usd,
        max_turns=int(sub.get("orchestrator_max_turns", 60)),
        cwd=str(cfg.root),
        env={"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": str(sub.get("max_spawn_depth", 1)),
             "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": str(sub.get("max_concurrent", 4))},
    )


def describe_options(opts: Any) -> dict[str, Any]:
    return {
        "model": opts.model, "fallback_model": opts.fallback_model, "max_budget_usd": opts.max_budget_usd,
        "permission_mode": opts.permission_mode, "tools": opts.tools, "skills": opts.skills,
        "allowed_tools_count": len(opts.allowed_tools), "disallowed_tools": opts.disallowed_tools,
        "subagents": {n: {"model": d.model, "tools": d.tools, "skills": d.skills, "maxTurns": d.maxTurns}
                      for n, d in (opts.agents or {}).items()},
        "mcp_servers": list(opts.mcp_servers), "hook_events": list(opts.hooks), "env": opts.env,
    }


def _record_run(ledger: Ledger, plan: JobPlan, status: str, *, dry_run: bool, started: str,
                cost_usd: float = 0.0, cost_krw: float = 0.0, session_id: str = "", turns: int = 0,
                error: str = "") -> None:
    ledger.execute(
        "INSERT INTO job_runs(run_id, job_id, started_at, finished_at, status, cost_usd, cost_krw, session_id,"
        " num_turns, error, dry_run) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (plan.run_id, plan.job_id, started, ledger.now_iso(), status, cost_usd, cost_krw, session_id, turns,
         error or plan.skipped, int(dry_run)))
    ledger.audit("runner", "job." + status.lower(), plan.job_id, {"run_id": plan.run_id, "cost_usd": cost_usd})


async def run_job_async(cfg: Any, ledger: Ledger, job_id: str, *, dry_run: bool = False,
                        max_budget_usd: float | None = None, force: bool = False,
                        on_message: Any = None) -> dict[str, Any]:
    started = ledger.now_iso()
    plan = plan_job(cfg, ledger, job_id, max_budget_usd=max_budget_usd, force=force, issue_tokens=not dry_run)
    if plan.skipped:
        _record_run(ledger, plan, "SKIPPED", dry_run=dry_run, started=started)
        return {"run_id": plan.run_id, "job_id": job_id, "status": "SKIPPED", "reason": plan.skipped}

    tools = CompanyTools(cfg, ledger, run_id=plan.run_id)
    hooks = GovernanceHooks(cfg, ledger, run_id=plan.run_id)
    opts = build_options(cfg, ledger, plan, tools=tools, hooks=hooks)
    if dry_run:
        _record_run(ledger, plan, "DRY_RUN", dry_run=True, started=started)
        return {"run_id": plan.run_id, "job_id": job_id, "status": "DRY_RUN", "prompt": plan.prompt,
                "options": describe_options(opts)}

    from claude_agent_sdk import ResultMessage, query

    result: dict[str, Any] = {"run_id": plan.run_id, "job_id": job_id}
    cost_usd, session_id, turns, final_text, status, err = 0.0, "", 0, "", "SUCCESS", ""
    try:
        async for msg in query(prompt=plan.prompt, options=opts):
            if on_message:
                on_message(msg)
            if isinstance(msg, ResultMessage):
                cost_usd = float(msg.total_cost_usd or 0.0)
                session_id, turns = msg.session_id, msg.num_turns
                final_text = msg.result or ""
                if msg.is_error:
                    status, err = "ERROR", msg.subtype
    except Exception as e:  # noqa: BLE001 — SDK는 오류 결과 후 예외를 던질 수 있음
        status, err = "ERROR", f"{type(e).__name__}: {e}"
    cost_krw = usd_to_krw(cfg, cost_usd)
    if cost_usd:
        ledger.record_cost(amount_krw=cost_krw, amount_usd=cost_usd, kind="llm", agent_id=ORCHESTRATOR_ID,
                           job_run_id=plan.run_id, note=job_id)
    _record_run(ledger, plan, status, dry_run=False, started=started, cost_usd=cost_usd, cost_krw=cost_krw,
                session_id=session_id, turns=turns, error=err)
    result.update(status=status, error=err, cost_usd=cost_usd, cost_krw=cost_krw, session_id=session_id,
                  summary=final_text, denials=hooks.denials)
    return result


def run_job(cfg: Any, ledger: Ledger, job_id: str, **kw: Any) -> dict[str, Any]:
    return asyncio.run(run_job_async(cfg, ledger, job_id, **kw))


def stale_tokens_cleanup(ledger: Ledger) -> int:
    """만료된 미사용 토큰 정리(감사용으로 used_at=expired 표시)."""
    now = ledger.now_iso()
    cur = ledger.execute("UPDATE tokens SET used_at='expired' WHERE used_at IS NULL AND expires_at < ?", (now,))
    return cur.rowcount


__all__ = ["plan_job", "build_options", "run_job", "run_job_async", "describe_options", "JobPlan",
           "stale_tokens_cleanup"]
