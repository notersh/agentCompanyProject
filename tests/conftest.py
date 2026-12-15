from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from aicompany.config import Config
from aicompany.db import Ledger


class Clock:
    def __init__(self, start: datetime):
        self.t = start

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **kw) -> None:
        self.t += timedelta(**kw)


@pytest.fixture
def cfg() -> Config:
    return Config.load()


@pytest.fixture
def clock() -> Clock:
    return Clock(datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc))


@pytest.fixture
def ledger(cfg, clock) -> Ledger:
    led = Ledger(":memory:", clock=clock)
    led.sync_agents(cfg)
    return led


GOOD_BODY = """# 1인 가구 전기밥솥 고르는 법

이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다. 결론부터 말하면 3인분 용량이 가장 실용적입니다.

## 용량 비교
3인분과 6인분을 직접 비교한 표입니다.

## 전기요금 계산
월 30회 사용 기준 계산 결과입니다. 출처: https://www.korea.kr/briefing

## 체크리스트
- 내솥 코팅
- 예약 기능

![밥솥](img/rice.png)

[구매 링크](https://link.coupang.com/a/abc)

이 글은 AI 활용 도구의 도움을 받아 작성되었으며, 사실관계는 게시 전 검수를 거쳤습니다.
"""

GOOD_IMAGES = [{"src": "img/rice.png", "license": "CC0", "source": "https://pixabay.com/x"}]
GOOD_SOURCES = ["https://www.korea.kr/briefing", "https://www.kca.go.kr/report"]


@pytest.fixture
def good_post():
    return {"title": "1인 가구 전기밥솥 고르는 법", "body": GOOD_BODY, "images": GOOD_IMAGES,
            "sources": GOOD_SOURCES}
