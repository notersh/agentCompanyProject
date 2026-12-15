"""상태 머신 테스트 (QA-01, TSK-01·02·05)"""
import pytest

from aicompany.state_machine import InvalidTransition, create_task, get_task, transition


def _task(ledger):
    return create_task(ledger, type="blog.write", created_by="PLAN.CONTENT", assignee="BLOG.WRITER",
                       acceptance_criteria=["1500자 이상"])


def test_create_assigns(ledger):
    t = _task(ledger)
    assert get_task(ledger, t)["status"] == "ASSIGNED"


def test_requires_acceptance_criteria(ledger):
    with pytest.raises(ValueError):
        create_task(ledger, type="x", created_by="a", acceptance_criteria=[])


def test_invalid_transition(ledger):
    t = _task(ledger)
    with pytest.raises(InvalidTransition):
        transition(ledger, t, "PUBLISHED" if False else "DONE", "x")


def test_agent_cannot_approve(ledger):
    t = _task(ledger)
    transition(ledger, t, "IN_PROGRESS", "BLOG.WRITER", by_agent=True)
    transition(ledger, t, "SELF_CHECKED", "BLOG.WRITER", by_agent=True)
    transition(ledger, t, "IN_REVIEW", "BLOG.WRITER", by_agent=True)
    with pytest.raises(InvalidTransition):
        transition(ledger, t, "APPROVED", "BLOG.WRITER", by_agent=True)


def test_retry_limit_escalates(ledger):
    t = _task(ledger)
    transition(ledger, t, "IN_PROGRESS", "w")
    final = None
    for _ in range(4):
        transition(ledger, t, "FAILED", "w")
        final = transition(ledger, t, "RETRY", "reliability")
        if final == "ESCALATED":
            break
        transition(ledger, t, "IN_PROGRESS", "w")
    assert final == "ESCALATED"
    assert get_task(ledger, t)["retries"] == 3


def test_revision_limit_escalates(ledger):
    t = _task(ledger)
    results = []
    transition(ledger, t, "IN_PROGRESS", "w")
    for _ in range(3):
        transition(ledger, t, "SELF_CHECKED", "w")
        transition(ledger, t, "IN_REVIEW", "w")
        r = transition(ledger, t, "REVISION", "gate")
        results.append(r)
        if r == "ESCALATED":
            break
        transition(ledger, t, "IN_PROGRESS", "w")
    assert results == ["REVISION", "REVISION", "ESCALATED"]


def test_events_and_audit_written(ledger):
    t = _task(ledger)
    ev = ledger.query("SELECT * FROM task_events WHERE task_id=?", (t,))
    assert [e["to_status"] for e in ev] == ["READY", "ASSIGNED"]
    assert ledger.verify_audit_chain() is None
