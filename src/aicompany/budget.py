"""예산·비용 (문서 05 C2, 문서 11 BUD-01~04).

계층: 월 예산 > 일 예산 > 잡 예산(SDK max_budget_usd) > 업무 예산(task.budget_krw).
"""
from __future__ import annotations

from typing import Any

from .db import Ledger


class BudgetExceeded(RuntimeError):
    pass


def _month_start(ledger: Ledger):
    return ledger.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _day_start(ledger: Ledger):
    return ledger.now().replace(hour=0, minute=0, second=0, microsecond=0)


def month_spent(ledger: Ledger) -> float:
    return ledger.spent_krw_since(_month_start(ledger))


def day_spent(ledger: Ledger) -> float:
    return ledger.spent_krw_since(_day_start(ledger))


def month_used_ratio(ledger: Ledger, cfg: Any) -> float:
    monthly = float(cfg.runtime["budget"]["monthly_krw"])
    return month_spent(ledger) / monthly if monthly > 0 else 1.0


def remaining_krw(ledger: Ledger, cfg: Any) -> float:
    b = cfg.runtime["budget"]
    return max(0.0, min(float(b["monthly_krw"]) - month_spent(ledger), float(b["daily_krw"]) - day_spent(ledger)))


def job_budget_usd(ledger: Ledger, cfg: Any, job: dict[str, Any], override_usd: float | None = None) -> float:
    """SDK max_budget_usd로 넘길 값 = min(잡 한도, 남은 일/월 예산). 0이면 실행하지 않는다."""
    b = cfg.runtime["budget"]
    rate = float(b["usd_krw"])
    job_krw = float(job.get("budget_krw", b["default_job_krw"]))
    usd = min(job_krw, remaining_krw(ledger, cfg)) / rate
    if override_usd is not None:
        usd = min(usd, override_usd)
    return round(max(usd, 0.0), 4)


def ensure_can_spend(ledger: Ledger, cfg: Any, amount_krw: float) -> None:
    if ledger.kill_switch_on():
        raise BudgetExceeded("킬 스위치 ON")
    if ledger.spend_frozen():
        raise BudgetExceeded("FinOps 지출 동결(spend_frozen)")
    rem = remaining_krw(ledger, cfg)
    if amount_krw > rem:
        raise BudgetExceeded(f"예산 부족: 요청 {amount_krw:.0f}원 > 잔여 {rem:.0f}원")


def usd_to_krw(cfg: Any, usd: float) -> float:
    return round(float(usd) * float(cfg.runtime["budget"]["usd_krw"]), 2)
