"""agents.yaml → Claude Agent SDK 서브에이전트(AgentDefinition) (문서 11 AGT-01~05).

- 이름 규칙: BLOG.WRITER → blog-writer (SDK agent_type과 동일). 메인 세션(오케스트레이터) = CEO.COS.
- 도구: 추상 권한 → tool_permissions.yaml 매핑 → 내장 도구 + mcp__company__* (최소 권한)
- 2-Agent 규칙(문서 05 D3): 비신뢰 입력 도구를 가진 역할에서는 게시·지출 도구를 제거하고 disallowedTools로도 막는다.
- 모델: 티어 S/M/L → opus/sonnet/haiku (runtime.yaml overrides로 작성≠검수 보장)
- 프롬프트: agents/prompts/_common.md + agents/prompts/<ID>.md (없으면 역할 카드로 생성)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

ORCHESTRATOR_ID = "CEO.COS"
AGENT_TOOL_NAMES = ("Agent", "Task")      # 서브에이전트 호출 도구(신·구 이름)


def subagent_name(agent_id: str) -> str:
    return agent_id.lower().replace(".", "-")


@dataclass
class RoleSpec:
    agent_id: str
    name: str                      # SDK 서브에이전트 이름
    description: str
    prompt: str
    tools: list[str]
    disallowed: list[str]
    model: str
    skills: list[str]
    max_turns: int
    effort: str
    untrusted: bool                # 외부 입력을 읽는 역할인지


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def role_prompt(cfg: Any, agent: dict[str, Any]) -> str:
    pdir = cfg.root / "agents" / "prompts"
    common = _read(pdir / "_common.md")
    specific = _read(pdir / f"{agent['id']}.md")
    card = (
        f"## 역할 카드\n- 역할 ID: {agent['id']} (도구 호출 시 actor로 사용)\n- 이름: {agent['name']}\n"
        f"- 팀: {agent['team']} / 보고 대상: {agent['reports_to']}\n- 산출물 기본 결재 등급: {agent['approval']}\n"
        f"- KPI: {', '.join(agent.get('kpi', []))}\n"
    )
    if not specific:
        specific = (f"# {agent['name']}\n\n역할 전용 프롬프트가 아직 없다(가동 전 작성 필요). 역할 카드와 공통 규칙에 따라"
                    " 업무 원장(task_get)의 수용 기준을 충족하는 산출물만 만든다.\n")
    return "\n\n".join(x.strip() for x in (common, card, specific) if x.strip()) + "\n"


def build_role_specs(cfg: Any, phase: int | None = None, include_orchestrator: bool = False) -> dict[str, RoleSpec]:
    untrusted_tools = set(cfg.tool_class("untrusted_input"))
    outward = set(cfg.tool_class("publish")) | set(cfg.tool_class("spend"))
    forbidden = list(cfg.tool_class("forbidden_builtin"))
    sub = cfg.runtime.get("subagents", {})
    specs: dict[str, RoleSpec] = {}
    for a in cfg.active_agents(phase):
        if a["id"] == ORCHESTRATOR_ID and not include_orchestrator:
            continue
        resolved = cfg.resolve_tools(a["id"])
        builtin = list(resolved["builtin"])
        company = list(resolved["company"])
        untrusted = bool(set(builtin) & untrusted_tools)
        disallowed = list(forbidden) + ["Agent(fork)"]
        if untrusted:
            removed = [t for t in company if t in outward]
            company = [t for t in company if t not in outward]
            disallowed += [cfg.mcp_name(t) for t in sorted(outward)]
            if removed:
                # 설정 실수로 외부입력+게시가 한 역할에 몰리면 게시를 제거(2-Agent 규칙 우선)
                a = {**a, "note": (a.get("note", "") + f" [2-Agent: {removed} 제거]").strip()}
        tools = builtin + [cfg.mcp_name(t) for t in company]
        tier = a["tier"]
        desc = (f"{a['name']} ({a['id']}, {a['team']}). " + (a.get("note") or "")
                + f" 담당 업무 유형의 업무 ID를 주면 원장에서 읽어 수행한다. KPI: {', '.join(a.get('kpi', [])[:2])}")
        specs[a["id"]] = RoleSpec(
            agent_id=a["id"], name=subagent_name(a["id"]), description=desc.strip(),
            prompt=role_prompt(cfg, a), tools=tools, disallowed=sorted(set(disallowed)),
            model=cfg.model_for(a["id"]), skills=cfg.skills_for(a["id"]),
            max_turns=int(sub.get("max_turns_by_tier", {}).get(tier, 20)),
            effort=str(sub.get("effort_by_tier", {}).get(tier, "medium")), untrusted=untrusted)
    return specs


def orchestrator_tools(cfg: Any) -> list[str]:
    """메인 세션(Chief of Staff) 도구: CEO.COS 권한 + 서브에이전트 호출."""
    r = cfg.resolve_tools(ORCHESTRATOR_ID)
    company = set(r["company"]) | {"task_list", "report_metrics", "opportunity_card_list", "notify_ceo",
                                   "approval_request", "task_create", "artifact_get"}
    return list(r["builtin"]) + ["Agent"] + [cfg.mcp_name(t) for t in sorted(company)]


def build_agent_definitions(cfg: Any, phase: int | None = None,
                            only: list[str] | None = None) -> dict[str, Any]:
    """SDK AgentDefinition 딕셔너리(키 = 서브에이전트 이름)."""
    from claude_agent_sdk import AgentDefinition

    defs: dict[str, Any] = {}
    for aid, s in build_role_specs(cfg, phase).items():
        if only and aid not in only:
            continue
        defs[s.name] = AgentDefinition(
            description=s.description, prompt=s.prompt, tools=s.tools, disallowedTools=s.disallowed,
            model=s.model, skills=s.skills or None, maxTurns=s.max_turns, effort=s.effort)
    return defs


def allowed_tools_by_agent_type(cfg: Any, phase: int | None = None) -> dict[str, set[str]]:
    """훅의 허용목록 재확인용: agent_type(서브에이전트 이름) → 도구 집합. '' = 메인 세션."""
    out = {s.name: set(s.tools) for s in build_role_specs(cfg, phase).values()}
    out[""] = set(orchestrator_tools(cfg)) | set(AGENT_TOOL_NAMES)
    return out


def agent_id_by_type(cfg: Any) -> dict[str, str]:
    m = {subagent_name(a["id"]): a["id"] for a in cfg.agents}
    m[""] = ORCHESTRATOR_ID
    return m
