---
name: sop-revision
description: 반려·사고 패턴으로 SOP 개정안을 만드는 SOP. KNW.SOP·KNW.MEMORY가 사용.
---

# SOP 개정 SOP (문서 04 §4.7)

트리거: 동일 반려 사유코드 30일 내 3회(엔진이 sop.revise 업무 자동 생성), 사고 사후 분석.
1. 해당 반려·사고 기록을 모은다(task_get, report_metrics).
2. 근본 원인을 '프롬프트 / 스킬 / 규칙 / 데이터' 중 하나로 분류한다.
3. 개정안: 바꿀 파일 경로, 변경 전/후, 기대 효과, 측정 방법.
4. `change_request(kind=sop_change_request 또는 git_pr)`로 결재(R2) 요청. 직접 수정하지 않는다.

<!-- 요구사항 SKL-10 (문서 11) -->
