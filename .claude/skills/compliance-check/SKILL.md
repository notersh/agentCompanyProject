---
name: compliance-check
description: 컴플라이언스 게이트 SOP(표시광고법·플랫폼 정책·저작권·YMYL). GOV.COMPLIANCE가 사용.
---

# 컴플라이언스 점검 SOP

| 항목 | 기준 | 위반 시 |
|-----|-----|-------|
| 대가성 문구 | 제휴 포함 시 제목 또는 첫 문단 이전 | FAIL |
| AI 활용 고지 | 본문 하단 고지 블록 | FAIL |
| 과장·단정 | knowledge/blocklist.txt | FAIL |
| 링크 | knowledge/link_whitelist.txt 도메인만 | FAIL |
| 이미지 | license + source 메타 100% | FAIL |
| YMYL | 건강·금융·법률 단정 금지, 전문가 상담 문구 | FAIL 또는 R3 플래그 |

규칙 게이트 COMPLIANCE가 FAIL이면 절대 PASS로 기록하지 않는다. 애매하면 FAIL + 사유.

<!-- 요구사항 SKL-06 / GAT-08 (문서 11) -->
