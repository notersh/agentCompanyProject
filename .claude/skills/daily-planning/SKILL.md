---
name: daily-planning
description: 기회 카드와 예산·용량으로 오늘 생산 계획을 확정하는 SOP. planning 잡에서 사용.
---

# 일일 생산 계획 SOP (문서 04 §8 planning)

1. `report_metrics`로 오늘 잔여 예산과 어제 처리량을 확인한다.
2. `opportunity_card_list`에서 점수 상위 카드부터, 같은 주제 클러스터는 하루 2건 이하로 고른다.
3. 생산량 = min(예산 허용량, 검수 용량, 카드 수). Phase 1 기본 블로그 1~3건.
4. 업무마다 `task_create`:
   - type=blog.write, is_external=true, channel=blog_main, template_version=blog.write@v1
   - topic_cluster(신규 클러스터면 결재 R2로 올라간다), budget_krw
   - acceptance_criteria: 분량·구조(H2≥3)·출처(≥2)·고유 가치 섹션·대가성 문구 위치
5. 예산·용량 초과 계획은 만들지 않는다(초과 시 R3 결재 대상).

<!-- 요구사항 SKL-02 (문서 11) -->
