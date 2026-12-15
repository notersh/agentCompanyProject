"""예산·할당 테스트 (QA-01, BUD-01~04, TSK-04)"""
import pytest

from aicompany import budget
from aicompany.assignment import WorkerStats, assign


def test_job_budget_caps_to_remaining(cfg, ledger):
    job = {"id": "research", "budget_krw": 3000}
    assert budget.job_budget_usd(ledger, cfg, job) == round(3000 / 1400, 4)
    ledger.record_cost(amount_krw=14000, kind="llm")
    assert budget.job_budget_usd(ledger, cfg, job) == round(1000 / 1400, 4)
    ledger.record_cost(amount_krw=1000, kind="llm")
    assert budget.job_budget_usd(ledger, cfg, job) == 0


def test_ensure_can_spend(cfg, ledger):
    budget.ensure_can_spend(ledger, cfg, 100)
    ledger.set_setting("spend_frozen", "on")
    with pytest.raises(budget.BudgetExceeded):
        budget.ensure_can_spend(ledger, cfg, 100)


def test_assignment_constraints(cfg):
    assert assign(cfg, "blog.write") == "BLOG.WRITER"
    assert assign(cfg, "blog.write", exclude={"BLOG.WRITER"}) is None       # 자기검수·대체 불가
    assert assign(cfg, "tistory.write") is None                             # Phase 2 역할
    assert assign(cfg, "research.keyword",
                  stats={"RES.KW.LONGTAIL": WorkerStats(budget_headroom=0)}) in {"RES.KW.VOLUME", "RES.KW.DIFFICULTY", "RES.KW.SEOOPP"}
    assert assign(cfg, "review.qa", statuses={"GOV.QA": "suspended"}) is None
