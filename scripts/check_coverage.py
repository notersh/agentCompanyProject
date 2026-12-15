#!/usr/bin/env python3
"""누락 점검 스크립트 (문서 12 D14, 문서 11 QA-04).

설계 문서(11)의 요구사항 ID와 설정·코드·프롬프트·스킬이 서로 빠짐없이 연결됐는지 검사한다.
누락이 있으면 목록을 출력하고 종료 코드 1.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aicompany.agents_factory import ORCHESTRATOR_ID, build_role_specs  # noqa: E402
from aicompany.approval import RULE_PREDICATES  # noqa: E402
from aicompany.config import Config  # noqa: E402
from aicompany.tools import TOOL_SPECS  # noqa: E402

DOC11 = ROOT / "docs" / "11_ClaudeAgentSDK_구현요구사항_레퍼런스분석.md"
ID_RE = re.compile(r"\b(CFG|LED|TSK|APV|GAT|BUD|HOK|TOL|AGT|SKL|RUN|QA)-(\d{2}(?:\s?[~·,]\s?\d{2})*)")
MANUAL_IDS = {"QA-06", "RUN-04"}   # 라이브 스모크(사람 승인)·cron 예시(문서 12 §3)


def expand(text: str) -> set[str]:
    out: set[str] = set()
    for m in ID_RE.finditer(text):
        pre, body = m.group(1), m.group(2)
        for part in re.split(r"\s?[·,]\s?", body):
            a, _, b = part.partition("~")
            for n in range(int(a), int(b or a) + 1):
                out.add(f"{pre}-{n:02d}")
    return out


def defined_ids() -> set[str]:
    ids = set()
    for line in DOC11.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*((?:CFG|LED|TSK|APV|GAT|BUD|HOK|TOL|AGT|SKL|RUN|QA)-\d{2})\s*\|", line)
        if m:
            ids.add(m.group(1))
    return ids


def implemented_ids() -> set[str]:
    ids: set[str] = set()
    for base in ("src", "tests", "config", "scripts", ".github", "agents", ".claude"):
        for p in (ROOT / base).rglob("*"):
            if p.is_file() and p.suffix in (".py", ".yaml", ".yml", ".json", ".md"):
                ids |= expand(p.read_text(encoding="utf-8"))
    return ids


def main() -> int:
    cfg = Config.load(ROOT)
    problems: list[str] = []

    # 1. 문서 11 요구사항 ID → 구현(코드·설정·테스트에 ID 표기)
    missing = sorted(defined_ids() - implemented_ids() - MANUAL_IDS)
    problems += [f"요구사항 미구현(코드에 ID 표기 없음): {i}" for i in missing]

    # 2. 문서 11 도구 표 ↔ TOOL_SPECS
    doc = DOC11.read_text(encoding="utf-8")
    doc_tools = set(re.findall(r"\|\s*TOL-\d{2}\s*\|\s*`([a-z_]+)`", doc))
    doc_tools |= {t for row in re.findall(r"\|\s*TOL-\d{2}\s*\|\s*`[a-z_]+` / `([a-z_]+)`", doc) for t in [row]}
    problems += [f"문서 11에 있으나 구현 없는 도구: {t}" for t in sorted(doc_tools - set(TOOL_SPECS))]
    problems += [f"구현됐으나 문서 11에 없는 도구: {t}" for t in sorted(set(TOOL_SPECS) - doc_tools)]

    # 3. 모든 도구가 어떤 권한으로든 도달 가능(고아 도구 금지)
    reachable = set(cfg.tool_permissions["common"].get("company", []))
    for m in cfg.tool_permissions["permissions"].values():
        reachable |= set(m.get("company", []))
    problems += [f"어떤 역할도 쓸 수 없는 도구: {t}" for t in sorted(set(TOOL_SPECS) - reachable)]
    problems += [f"매핑표에 있으나 구현 없는 도구: {t}" for t in sorted(reachable - set(TOOL_SPECS))]

    # 4. 결재 규칙 YAML ↔ 실행 술어
    yaml_rules = {r["id"] for r in cfg.approval_matrix["rules"]}
    problems += [f"결재 규칙 술어 누락: {r}" for r in sorted(yaml_rules - set(RULE_PREDICATES))]
    problems += [f"YAML에 없는 결재 술어: {r}" for r in sorted(set(RULE_PREDICATES) - yaml_rules)]

    # 5. 현재 Phase 가동 역할의 전용 프롬프트
    pdir = ROOT / "agents" / "prompts"
    for a in cfg.active_agents():
        if not (pdir / f"{a['id']}.md").exists():
            problems.append(f"Phase {cfg.current_phase} 역할 프롬프트 없음: {a['id']}")
    for f in ("_common.md", "_orchestrator.md"):
        if not (pdir / f).exists():
            problems.append(f"공통 프롬프트 없음: {f}")

    # 6. 스킬: 참조 ↔ 파일, 프런트매터 name 일치
    sdir = ROOT / ".claude" / "skills"
    existing = {}
    for d in sdir.iterdir() if sdir.exists() else []:
        sk = d / "SKILL.md"
        if not sk.exists():
            problems.append(f"SKILL.md 없음: {d.name}")
            continue
        m = re.search(r"^---\s*\nname:\s*(\S+)\s*\ndescription:\s*(.+?)\n---", sk.read_text(encoding="utf-8"), re.S)
        if not m or m.group(1) != d.name:
            problems.append(f"스킬 프런트매터 불일치: {d.name}")
        existing[d.name] = sk
    referenced = {s for skills in cfg.runtime.get("role_skills", {}).values() for s in skills}
    problems += [f"참조된 스킬 파일 없음: {s}" for s in sorted(referenced - set(existing))]
    problems += [f"어떤 역할도 쓰지 않는 스킬: {s}" for s in sorted(set(existing) - referenced)]

    # 7. 서브에이전트 구성: 2-Agent 규칙, 금지 도구, 작성≠검수 모델
    outward = {cfg.mcp_name(t) for t in cfg.tool_class("publish") + cfg.tool_class("spend")}
    for s in build_role_specs(cfg, 3).values():
        if s.untrusted and outward & set(s.tools):
            problems.append(f"2-Agent 규칙 위반: {s.agent_id}")
        if set(cfg.tool_class("forbidden_builtin")) & set(s.tools):
            problems.append(f"금지 내장 도구 부여: {s.agent_id}")
    writers = {cfg.model_for(w) for w in cfg.runtime["models"]["writer_roles"]}
    for r in cfg.runtime["models"]["reviewer_roles"]:
        if cfg.model_for(r) in writers:
            problems.append(f"검수 모델이 작성 모델과 겹침: {r}")

    # 8. 잡: 서브에이전트 없이 끝나는 잡(Phase 이내) 경고
    from aicompany.runner import _job_agents
    for jid, job in cfg.jobs.items():
        if int(job.get("phase", 1)) <= cfg.current_phase and not _job_agents(cfg, job) and jid != "youtube_weekly_cycle":
            problems.append(f"가동 서브에이전트가 없는 잡: {jid}")

    # 9. 문서 12 점검표가 문서 11 요구사항 그룹을 모두 다루는지
    doc12 = (ROOT / "docs" / "12_프레임워크_개발계획_및_누락점검.md").read_text(encoding="utf-8")
    for prefix in ("CFG", "LED", "TSK", "APV", "GAT", "BUD", "HOK", "TOL", "AGT", "SKL", "RUN", "QA"):
        if f"{prefix}-" not in doc12:
            problems.append(f"문서 12 점검표에 요구사항 그룹 누락: {prefix}")

    active = len(cfg.active_agents())
    print(f"요구사항 {len(defined_ids())}개 / 도구 {len(TOOL_SPECS)}개 / 스킬 {len(existing)}개 / "
          f"Phase {cfg.current_phase} 가동 역할 {active}개 (오케스트레이터 {ORCHESTRATOR_ID} 포함)")
    if problems:
        print(f"\n누락·불일치 {len(problems)}건:")
        for p in problems:
            print(" -", p)
        return 1
    print("누락 0건 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
