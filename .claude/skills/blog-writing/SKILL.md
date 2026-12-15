---
name: blog-writing
description: 블로그 글 작성·최적화 SOP(구조, 출처, 대가성 문구, AI 고지). blog.write 업무에서 사용.
---

# 블로그 작성 SOP v1 (template blog.write@v1)

## 구조
1. 제목(키워드 포함, 과장 금지) → 2. 첫 문단: (제휴 시) 대가성 문구 + 결론 요약
3. H2 3개 이상: 근거(출처) / **고유 가치 섹션**(직접 비교표·계산·체크리스트 중 1개 이상) / 선택 가이드
4. 요약 → 5. 출처 목록 → 6. AI 활용 고지(knowledge/compliance_templates.md)

## 체크리스트 (SELF_CHECKED 전 자가 점검)
- [ ] 1,500~2,500자, H2 ≥ 3
- [ ] 1차 출처 ≥ 2 (sources 필드에 URL)
- [ ] 제휴 링크가 있으면 대가성 문구가 제목 또는 첫 문단 안
- [ ] 이미지마다 license·source 메타
- [ ] 금칙어 없음(knowledge/blocklist.txt), 링크는 화이트리스트 도메인만
- [ ] 건강·금융·법률(YMYL)이면 단정 금지 + 전문가 상담 문구

## 저장
`artifact_save(kind=blog, title, body, sources, images, has_affiliate)` → `task_request_transition(SELF_CHECKED)`

<!-- 요구사항 SKL-03 (문서 11) -->
