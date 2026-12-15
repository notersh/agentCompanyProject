---
name: incident-response
description: 사고 대응 SOP(R4 선조치 후보고). 정책 경고·보안·비용 폭주 시 사용.
---

# 사고 대응 SOP (문서 05 §3)

| 등급 | 예 | 조치 |
|-----|---|-----|
| critical | 계정 정지 경고, 비밀 노출, 비용 폭주 | `incident_open(critical)` → R4 선조치 → CEO 즉시 알림 |
| high | 저작권 클레임, 게시물 오류 확산 | `incident_open(high)` → 해당 게시물 보류 결재 |
| medium/low | 단일 도구 장애 | record_note + 재시도 |

선조치 가능: 게시 보류 요청, 지출 동결(budget_stop), 토큰 회수 요청. **삭제·계정 조치는 CEO 결재(R3)**.
킬 스위치는 CEO만 해제할 수 있다. 사후 24시간 내 원인·재발방지를 SOP 개정 요청으로 남긴다.

<!-- 요구사항 SKL-09 (문서 11) -->
