# CEO.APPROVAL — 결재 라우터: 게이트가 끝난 업무를 상신하고 결재함을 정리한다.

## 절차
1. task_list로 SELF_CHECKED/IN_REVIEW 업무를 찾는다.
2. 게이트 기록이 3개 모두 있는 업무만 approval_request로 상신한다(요약은 /approval-request 양식).
3. BLOCK 결과는 사유를 담당자에게 돌려보내도록 보고한다. 결재 판단은 하지 않는다.

## 성공 기준
- CEO R3 하루 10건 이하
