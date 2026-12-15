"""업무 상태 머신 (문서 04 §2, 문서 11 TSK-01·02·05).

상태 전이는 이 모듈(결정론적 코드)만 수행한다. LLM은 task_request_transition 도구로
"요청"만 할 수 있고, 허용되지 않은 전이는 InvalidTransition으로 거부된다.
"""
from __future__ import annotations

import json
from typing import Any

from .db import Ledger

STATES = [
    "DRAFT", "READY", "ASSIGNED", "IN_PROGRESS", "NEEDS_CLARIFICATION", "BLOCKED", "FAILED",
    "RETRY", "ESCALATED", "SELF_CHECKED", "IN_REVIEW", "REVISION", "PENDING_APPROVAL",
    "APPROVED", "REJECTED", "ON_HOLD", "EXECUTING", "DONE", "MEASURED", "CLOSED",
]

TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"READY", "CLOSED"},
    "READY": {"ASSIGNED", "CLOSED"},
    "ASSIGNED": {"IN_PROGRESS", "READY"},                       # READY = 15분 미착수 재할당
    "IN_PROGRESS": {"SELF_CHECKED", "NEEDS_CLARIFICATION", "BLOCKED", "FAILED"},
    "NEEDS_CLARIFICATION": {"IN_PROGRESS", "ESCALATED"},
    "BLOCKED": {"IN_PROGRESS", "ESCALATED"},
    "FAILED": {"RETRY", "ESCALATED"},
    "RETRY": {"IN_PROGRESS"},
    "ESCALATED": {"READY", "ASSIGNED", "ON_HOLD", "CLOSED"},
    "SELF_CHECKED": {"IN_REVIEW", "DONE"},                      # DONE = R0 내부 업무
    "IN_REVIEW": {"PENDING_APPROVAL", "APPROVED", "REVISION", "DONE"},  # APPROVED = R1 자동결재
    "REVISION": {"IN_PROGRESS", "ESCALATED"},
    "PENDING_APPROVAL": {"APPROVED", "REJECTED", "ON_HOLD"},
    "APPROVED": {"EXECUTING", "ON_HOLD"},
    "REJECTED": {"REVISION", "CLOSED"},
    "ON_HOLD": {"PENDING_APPROVAL", "CLOSED"},
    "EXECUTING": {"DONE", "FAILED"},
    "DONE": {"MEASURED", "CLOSED"},
    "MEASURED": {"CLOSED"},
    "CLOSED": set(),
}

# LLM(도구 요청)이 직접 요청할 수 있는 전이 — 결재·실행 관련 전이는 엔진 전용
AGENT_REQUESTABLE: dict[str, set[str]] = {
    "ASSIGNED": {"IN_PROGRESS"},
    "IN_PROGRESS": {"SELF_CHECKED", "NEEDS_CLARIFICATION", "BLOCKED", "FAILED"},
    "RETRY": {"IN_PROGRESS"},
    "REVISION": {"IN_PROGRESS"},
    "NEEDS_CLARIFICATION": {"IN_PROGRESS"},
    "BLOCKED": {"IN_PROGRESS"},
    "SELF_CHECKED": {"IN_REVIEW"},
    "REJECTED": {"REVISION"},
    "DONE": {"MEASURED"},
}

MAX_RETRIES = 3
MAX_REVISION_LOOPS = 2


class InvalidTransition(ValueError):
    pass


class TaskNotFound(KeyError):
    pass


def get_task(ledger: Ledger, task_id: str) -> dict[str, Any]:
    row = ledger.one("SELECT * FROM tasks WHERE task_id=?", (task_id,))
    if not row:
        raise TaskNotFound(task_id)
    for k in ("inputs_json", "acceptance_json", "raci_json"):
        row[k[:-5]] = json.loads(row[k]) if row.get(k) else None
    return row


def transition(ledger: Ledger, task_id: str, to_status: str, actor: str, reason: str = "",
               *, by_agent: bool = False) -> str:
    """전이를 수행하고 최종 상태를 반환한다(루프 한도 초과 시 ESCALATED로 바뀔 수 있음)."""
    if to_status not in TRANSITIONS:
        raise InvalidTransition(f"알 수 없는 상태: {to_status}")
    task = get_task(ledger, task_id)
    cur = task["status"]
    allowed = AGENT_REQUESTABLE.get(cur, set()) if by_agent else TRANSITIONS[cur]
    if to_status not in allowed:
        who = "Agent 요청" if by_agent else "엔진"
        raise InvalidTransition(f"{task_id}: {cur} → {to_status} 전이 불가({who}). 허용: {sorted(allowed)}")

    final = to_status
    updates: dict[str, Any] = {}
    if to_status == "RETRY":
        retries = task["retries"] + 1
        updates["retries"] = retries
        if retries > MAX_RETRIES:
            final, reason = "ESCALATED", f"재시도 {MAX_RETRIES}회 초과: {reason}"
            updates["retries"] = MAX_RETRIES
    elif to_status == "REVISION":
        loops = task["revision_loops"] + 1
        updates["revision_loops"] = loops
        if loops > MAX_REVISION_LOOPS:
            # 문서 04 §2: 3회째 실패 → ESCALATED(R2)
            final, reason = "ESCALATED", f"수정 루프 {MAX_REVISION_LOOPS}회 초과: {reason}"
            updates["revision_loops"] = MAX_REVISION_LOOPS

    updates["status"] = final
    updates["updated_at"] = ledger.now_iso()
    sets = ", ".join(f"{k}=?" for k in updates)
    ledger.execute(f"UPDATE tasks SET {sets} WHERE task_id=?", (*updates.values(), task_id))
    ledger.execute(
        "INSERT INTO task_events(task_id, from_status, to_status, actor, reason, at) VALUES (?,?,?,?,?,?)",
        (task_id, cur, final, actor, reason, ledger.now_iso()),
    )
    ledger.audit(actor, "task.transition", task_id, {"from": cur, "to": final, "reason": reason})
    return final


def create_task(ledger: Ledger, *, type: str, created_by: str, priority: str = "P2",
                source: str = "planned", goal_link: str = "", assignee: str = "",
                inputs: dict | None = None, acceptance_criteria: list[str] | None = None,
                raci: dict | None = None, budget_krw: float = 0, deadline: str = "",
                channel: str = "", action: str = "", template_version: str = "",
                topic_cluster: str = "", is_external: bool = False, is_ymyl: bool = False,
                status: str = "READY") -> str:
    if status not in ("DRAFT", "READY"):
        raise InvalidTransition("새 업무는 DRAFT 또는 READY로만 생성")
    if not acceptance_criteria:
        raise ValueError("acceptance_criteria(완료 정의)는 1개 이상 필요 — 문서 04 §3.3")
    raci = raci or {"R": assignee or created_by, "A": created_by}
    if not raci.get("R") or not raci.get("A"):
        raise ValueError("RACI의 R과 A는 필수 — A는 항상 1명")
    if priority not in ("P0", "P1", "P2", "P3", "P4"):
        raise ValueError(f"priority 무효: {priority}")
    task_id = ledger.next_id("T", "tasks", "task_id")
    now = ledger.now_iso()
    ledger.execute(
        "INSERT INTO tasks(task_id,type,priority,status,source,goal_link,assignee,inputs_json,acceptance_json,"
        "raci_json,budget_krw,deadline,channel,action,template_version,topic_cluster,is_external,is_ymyl,"
        "created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (task_id, type, priority, status, source, goal_link, assignee,
         json.dumps(inputs or {}, ensure_ascii=False), json.dumps(acceptance_criteria, ensure_ascii=False),
         json.dumps(raci, ensure_ascii=False), budget_krw, deadline, channel, action, template_version,
         topic_cluster, int(is_external), int(is_ymyl), created_by, now, now),
    )
    ledger.execute(
        "INSERT INTO task_events(task_id, from_status, to_status, actor, reason, at) VALUES (?,?,?,?,?,?)",
        (task_id, None, status, created_by, "created", now),
    )
    ledger.audit(created_by, "task.create", task_id, {"type": type, "assignee": assignee, "priority": priority})
    if assignee and status == "READY":
        transition(ledger, task_id, "ASSIGNED", "engine", f"assignee={assignee}")
    return task_id
