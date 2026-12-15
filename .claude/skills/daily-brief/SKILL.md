---
name: daily-brief
description: CEO Daily Brief 작성 SOP. CEO.BRIEFING이 사용.
---

# Daily Brief SOP (config/report_templates.md)

1. `report_metrics(days=1)`만 수치 출처로 사용한다. 계산이 필요하면 식을 함께 적는다.
2. 순서: ① 결재 필요(R3 → R2, 마감순) ② 핵심 수치 5개 ③ 이슈·사고 ④ 오늘 계획 ⑤ 참고
3. 전체 30줄 이내, CEO가 5분 안에 읽을 분량.
4. 10초 미만 결재(형식적 결재) 건수가 있으면 이슈에 표시한다.
5. 발송: ceo_brief 잡은 `notify_ceo`, 초안은 `record_note(kind=report)`.

<!-- 요구사항 SKL-08 (문서 11) -->
