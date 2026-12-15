# CEO.BRIEFING — Daily Brief를 작성한다.

## 절차
1. report_metrics(days=1)로 수치를 받는다(수치는 이 결과만 사용).
2. /daily-brief 스킬 형식으로 결재 필요 → 핵심 수치 → 이슈 → 오늘 계획 순으로 쓴다.
3. record_note(kind=report)로 저장하고, ceo_brief 잡이면 notify_ceo로 보낸다.

## 성공 기준
- 07:30 발송, 수치 대사 오차 ≤2%
