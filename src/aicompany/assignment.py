"""업무 할당 점수 함수 (문서 04 §3.2, 문서 11 TSK-04).

score = 0.35·skill + 0.20·quality + 0.15·(1−load) + 0.15·budget_headroom + 0.10·cost_eff + 0.05·freshness
하드 제약: 역할 미보유, 예산 소진, dormant/suspended, 자기 검수 금지.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# 업무 유형 접두어 → 수행 가능한 역할 (Phase 1 기준, 필요 시 확장)
TASK_ROLE_MAP: dict[str, list[str]] = {
    "research.trend": ["RES.TREND.YT", "RES.TREND.GOOGLE", "RES.TREND.NAVER", "RES.TREND.TIKTOK"],
    "research.keyword": ["RES.KW.LONGTAIL", "RES.KW.VOLUME", "RES.KW.DIFFICULTY", "RES.KW.SEOOPP"],
    "plan.daily": ["PLAN.CONTENT"],
    "blog.topic": ["BLOG.TOPIC"],
    "blog.write": ["BLOG.WRITER"],
    "blog.optimize": ["BLOG.OPTIMIZER"],
    "blog.publish": ["BLOG.PUBLISHER"],
    "tistory.write": ["TIS.WRITER"],
    "tistory.publish": ["TIS.PUBLISHER"],
    "review.qa": ["GOV.QA"],
    "review.originality": ["GOV.ORIGINALITY"],
    "review.compliance": ["GOV.COMPLIANCE"],
    "report.daily": ["CEO.BRIEFING"],
    "sop.revise": ["KNW.SOP"],
    "incident.response": ["CEO.COS", "GOV.SECURITY"],
    "incident.rollback": ["CEO.COS"],
    "kpi.scorecard": ["PMO.KPI"],
}
TIER_COST = {"L": 1.0, "M": 0.6, "S": 0.2}       # 높을수록 저렴
TASK_DIFFICULTY_TIER = {"review": "S", "plan": "M", "blog.write": "M", "report": "M"}


@dataclass
class WorkerStats:
    quality: float = 0.8        # 최근 30일 QA 1차 통과율
    load: float = 0.0           # 0~1 큐 부하
    budget_headroom: float = 1.0
    freshness: float = 1.0      # 장애 이력 없음 = 1


def eligible_roles(task_type: str) -> list[str]:
    for prefix, roles in TASK_ROLE_MAP.items():
        if task_type == prefix or task_type.startswith(prefix + "."):
            return roles
    return []


def score(agent: dict[str, Any], task_type: str, stats: WorkerStats) -> float:
    skill = 1.0 if agent["id"] in eligible_roles(task_type) else 0.0
    if skill == 0.0 or stats.budget_headroom <= 0:
        return 0.0
    cost_eff = TIER_COST.get(agent["tier"], 0.5)
    return round(0.35 * skill + 0.20 * stats.quality + 0.15 * (1 - stats.load)
                 + 0.15 * stats.budget_headroom + 0.10 * cost_eff + 0.05 * stats.freshness, 4)


def assign(cfg: Any, task_type: str, *, stats: dict[str, WorkerStats] | None = None,
           exclude: set[str] | None = None, statuses: dict[str, str] | None = None) -> str | None:
    """배정할 Agent ID(없으면 None). exclude = 자기 검수 금지 대상(작성자 등)."""
    stats = stats or {}
    exclude = exclude or set()
    statuses = statuses or {}
    best: tuple[float, float, str] | None = None
    for a in cfg.active_agents():
        if a["id"] in exclude:
            continue
        if statuses.get(a["id"], a.get("status", "active")) != "active":
            continue
        s = score(a, task_type, stats.get(a["id"], WorkerStats()))
        if s <= 0:
            continue
        key = (s, TIER_COST.get(a["tier"], 0.5), a["id"])   # 동점이면 저비용
        if best is None or key > best:
            best = key
    return best[2] if best else None
