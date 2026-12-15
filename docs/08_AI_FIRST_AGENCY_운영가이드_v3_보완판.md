# AI FIRST AGENCY GROUP — LEVEL 0 OPERATION GUIDE v3.0 (보완판)

> **원본:** `agent ai comapny.txt` (Level 0 Operation Guide v1.0 + Cumulative Growth Model v2.0)
> **보완 근거:** [`01_원본분석_및_갭분석.md`](01_원본분석_및_갭분석.md)의 내부 모순 12건(C1~C12)과 누락 항목 38건(G1~G38)을 모두 반영
> **관련 문서:** 조직 상세 [03](03_보완_조직설계_Level0.md) · 프로세스 상세 [04](04_업무할당_결재_관리_프로세스.md) · 리스크 [05](05_리스크_분석_및_해결_Agent.md) · 로드맵 [06](06_프로젝트_수행_구성_로드맵.md) · 실행가이드 [09](09_실행가이드_1부_공통_사전준비_자동화구축.md) / [10](10_실행가이드_2부_역할별_상세.md)
> **작성일:** 2026-12-15
>
> 원본의 문장 구조(목적 → 수익원 → 목표 → 원칙 → 조직 → 업무 → 플로우 → 보고 → 최종 목표)를 그대로 따르고, 각 장에 **[보완]** 표시와 근거 Gap ID를 붙였다.
> 원본 내용 중 유지되는 것은 그대로 두고, 변경된 것은 "원본 → 변경" 으로 표기했다.

---

## 0. 변경 요약 (v1.0 → v3.0)

| 구분 | v1.0 (원본) | v3.0 (보완) | 근거 |
|-----|-----------|-----------|-----|
| 투자 | 초기 투자 없음 | **최소 운영예산** 월 6~21만원(Phase 1)부터 단계 증액, 6개월 누적 상한 CEO 승인 | C8, G15, G16 |
| 목표 기준 | 월 순이익 | 월 순이익(**확정 수익 기준**) = 매출 − 변동비 − 고정비 − 세금충당 | C7, G15, G17 |
| 목표 달성 시점 | 명시 없음 | 날짜가 아니라 **Stage-Gate 조건**으로 전환 | G19, G35 |
| CEO 역할 | 승인만 | 승인(R3) + **위임 불가 업무 8종** + 일 30분 시간 예산 | C10, G36 |
| 결재 | 정의 없음 | **R0~R4 5등급 위임전결**, SLA, 무응답 기본 동작, 반려 루프 | G1~G4 |
| 통제 조직 | 없음 | **Governance Office(8)**, **AgentOps(3)** 신설 | G5~G14, G20~G27 |
| Agent 수 | 30 (실제 기재 57) | 역할 **76개** 정의, 가동 Worker 12 → 24 → 40 | C1 |
| KPI | 산출량(일 10포스팅 등) | **성과·품질·비용·신뢰성** 4축 | §5 |
| 보고 체계 | 6단계 체인 | **원장 집계형** + 예외만 상향 | C9 |
| 보고 시각 | 08:00 / 21:00 혼재 | 21:00 초안 → **07:30 최종** | C2 |
| 수익원 | 10개 동시 | Level 0 = 7개(전자책·디지털상품은 조사만), 순차 가동 | C11 |
| Level 1 이후 HQ | Level 1에 Sales/Dev/PMO/DevOps HQ | Level 1 = Media HQ, 위 HQ는 Level 3 | C12 |
| Agent 제거 금지 | 유지 | 유지 + **휴면(dormant)** 상태 도입 | G38 |

---

## 1. 목적

**원본:** 초기 투자 없이 AI Agent 기반으로 수익을 창출한다.

**v3.0:** **최소 운영예산으로** AI Agent 기반 수익을 창출하되, ① 플랫폼 정책·법령을 준수하고, ② 모든 Agent 행위가 결재·감사 가능하며, ③ 대표는 하루 30분 이내의 결재로 회사를 운영할 수 있는 **"통제 가능한 자동화 회사"** 를 만든다. [C8, G1, G36]

---

## 2. 주요 수익원

| # | 수익원 | Level 0 상태 | 가동 Phase | 선행 조건 | 근거 |
|---|------|------------|----------|---------|-----|
| 1 | 블로그(WordPress 또는 네이버) | 운영 | 1 | 도메인/계정, 니치 확정 | — |
| 2 | 애드센스(블로그·티스토리) | 운영 | 1~2 | **사이트 승인**(양질 글 20~30편 누적 후 신청) | G31 |
| 3 | 쿠팡 파트너스 | 운영 | 1 | 가입·**최종 승인 요건**, 대가성 문구 | G10, G31 |
| 4 | 티스토리 | 운영 | 2 | Open API 종료 → 사람 1클릭 발행 체계 | G28 |
| 5 | 유튜브 쇼츠 | 운영 | 2 | 채널 개설, 합성콘텐츠 공개 설정 숙지 | G11 |
| 6 | CPA 마케팅 / 제휴마케팅 | 운영 | 2~3 | 네트워크 가입·광고주 승인, 금지 홍보 방식 확인 | G13 |
| 7 | 유튜브 롱폼 | 운영 | 3 | **YPP 요건**, YouTube API 감사(또는 사람 업로드) | G28, G31 |
| 8 | 네이버 애드포스트 | 선택 | 2 | 네이버 블로그 운영 시 | — |
| 9 | 전자책 | **조사만** (판매는 Level 1) | 3 | Digital Product Agent 후보 리포트 | C11 |
| 10 | 디지털 상품 | **조사만** (판매는 Level 1) | 3 | 동일 | C11 |

**[보완] 수익원 운영 규칙** [G29, E4]
- **니치 우선:** 채널마다 1개 니치(주제 영역). 니치는 스코어(수요 × RPM × 경쟁 역수 × CEO 경험 적합도)로 선정하고 CEO가 결재(R3).
- **포트폴리오 상한:** 단일 수익원 비중 ≤ 60% (Phase 3부터 측정).
- **이메일 리드는 Level 0부터 수집** — Level 1 뉴스레터의 자산. [G34]

---

## 3. Level 0 목표

### 3.1 재무 목표 (원본 유지 + 정의 보완)

| 단계 | 원본 | v3.0 정의 |
|-----|-----|---------|
| 1차 | 월 순이익 300만원 | **확정 수익 기준** 월 순이익 300만원 **3개월 연속** → Gate 3 |
| 2차 | 월 순이익 1,000만원 | 동일 기준 3개월 연속 → Level 1 진입 조건 중 하나 |
| 3차 | 월 순이익 3,000만원 | Level 1 이후 목표로 이관(누적 성장 모델 취지) |

**순이익 산식** [C7, G15]
```
월 순이익 = 확정 매출(애드센스·애드포스트·쿠팡·CPA·제휴 지급 확정분)
          − 변동비(LLM 토큰, 이미지/영상/TTS 크레딧)
          − 고정비(호스팅, 구독 도구, 도메인)
          − 세금 충당금(매출의 일정 비율, 세무사 자문으로 결정)
```
- 추정 매출(대시보드 실시간)과 확정 매출(정산 확정)을 **반드시 분리** 보고. [G17]

### 3.2 목표 분해 (원본 예시 유지 + 확장)

| 원본 | v3.0 |
|-----|-----|
| 월 300만원 → 주 75만원 → 일 10만원 | 월 → 주 → 일 **→ 채널 → 콘텐츠 유형** 단위까지 분해, 각 목표에 **달성 확률(Forecast)** 표시 |

### 3.3 운영 목표 [G35, G36]

| 지표 | Gate 1 (M2) | Gate 2 (M4) | Gate 3 (Level 0 안정) |
|-----|-----------|-----------|--------------------|
| 업무 성공률 | ≥ 90% | ≥ 93% | ≥ 95% |
| 2선 게이트 1차 통과율 | ≥ 80% | ≥ 85% | ≥ 90% |
| CEO 결재 시간 | ≤ 30분/일 | ≤ 30분/일 | ≤ 30분/일 |
| 외부 게시물 R1(자동결재) 비율 | — | ≥ 50% | ≥ 70% |
| 정책·보안 치명 사고 | 0 | 0 | 0(분기) |
| 비용/매출 | 측정 가능 | 추적 | ≤ 30% |

### 3.4 수익 발생 시간표 (현실 반영) [G19]
- 블로그 수익은 콘텐츠 축적 → 색인 → 유입까지 **수개월** 소요, 애드센스 승인 대기, 정산 지연이 겹친다.
- YPP는 구독자·시청시간(또는 쇼츠 조회수) 요건 충족이 필요하다.
- 따라서 **최소 6개월 운영자금(누적 지출 상한)** 을 Phase 0에서 CEO가 승인한다.

---

## 4. 핵심 원칙

### 4.1 원본 원칙 (유지)
1. 대표는 업무를 수행하지 않는다.
2. 대표는 승인만 수행한다.
3. 모든 업무는 Agent가 수행한다.
4. Agent는 KPI를 가진다.
5. Agent는 매일 업무한다.
6. Agent는 매일 보고한다.

### 4.2 보완 원칙 (신설)

| # | 원칙 | 의미 | 근거 |
|---|-----|-----|-----|
| 7 | **위임 불가 업무는 대표가 한다** | 사업자등록, 세무신고(세무사 위임 가능), 계정 본인인증·2FA, 결제수단, 계약 서명, 법적 분쟁 판단, Kill Switch 해제, 분기 샘플 열람 | C10 |
| 8 | **대표는 예외만 결재한다** | R3·R4만 CEO, 나머지는 위임전결 | G1, G2 |
| 9 | **작성자는 검수하지 않는다** | 생산 Agent ≠ 검수 Agent, 검수는 다른 모델·규칙 엔진 병행 | G8 |
| 10 | **검사 실패물은 결재 상신 불가** | QA·Originality·Compliance 중 하나라도 FAIL이면 차단 | G8~G12 |
| 11 | **물량보다 가치** | 대량·반복 생산 금지, 모든 콘텐츠에 고유 가치 요소 | G9 |
| 12 | **돈은 기본 거절** | 예산 초과·무응답 지출은 자동 반려, 100% 도달 시 Agent 정지 | G16 |
| 13 | **모든 행위는 기록된다** | 감사 로그(해시 체인), 결정 로그 | G5 |
| 14 | **최소 권한** | 게시·지출 권한은 결재 완료 업무에만 1회 발급, 외부 입력 처리 Agent는 게시 권한 없음 | G6, G26 |
| 15 | **멈출 수 있어야 한다** | Kill Switch, 해제는 대표만 | G7 |
| 16 | **공식 API 우선** | API가 없으면 "Agent 패키지 완성 → 사람 1클릭" | G13, G28 |
| 17 | **자율도는 실적으로 올린다** | A0 Shadow → A1 전수결재 → A2 팀장결재 → A3 자동결재 | G2 |
| 18 | **Agent는 제거하지 않고 휴면시킨다** | 원본 "제거 금지" 유지, 저성과는 dormant | G38 |

---

## 5. KPI 체계 [보완]

원본은 "Agent는 KPI를 가진다"만 정의. v3.0은 모든 Agent에 **4축 KPI** 를 부여한다.

| 축 | 내용 | 예 |
|---|-----|---|
| 성과(Outcome) | 산출물이 만든 결과 | 채택 주제의 30일 유입, 콘텐츠당 수익 |
| 품질(Quality) | 2선 게이트 1차 통과율, 게시 후 오류율 | QA 1차 통과율 ≥ 90% |
| 비용(Cost) | 업무·산출물당 원가, 예산 준수 | 블로그 1편 원가 |
| 신뢰성(Reliability) | 실패율, SLA 준수 | 실패율 ≤ 5% |

**원본 KPI 변경표** (상세 근거: 문서 01 §5)

| Agent | 원본 KPI | v3.0 KPI |
|------|---------|---------|
| Youtube Trend | 일 100개 분석 | 주 10장 이상 기회 카드, 채택률 ≥ 30% |
| Google Trend | 100개 주제 분석 | 채택률 ≥ 30% |
| Blog Topic | 일 20개 주제 | 채택률 ≥ 40% |
| Blog Writing | 일 10개 포스팅 | **일 2~3편(초기)**, QA 통과 ≥ 90%, 30일 유입/글 |
| Youtube Topic | 일 20개 | 주 10개 → 3~5편 제작, CTR·시청지속률 |
| Daily Briefing | 매일 오전 8시 보고 | **07:30** 정시율 100%, 대사 오차 ≤ 2%, CEO 읽기 ≤ 5분 |

**스코어카드 조치:** A(≥85) 자율도 상향 후보 / B(70~84) 유지 / C(50~69) 개선 업무 자동 생성 / D(<50, 2주) 휴면 후 재설계.

---

## 6. 조직도 (v3.0)

```
CEO (사람)
│
├─ CEO Assistant Office
│   ├─ Chief of Staff Agent ★
│   ├─ Daily Briefing Agent
│   ├─ Goal Management Agent
│   ├─ Risk Monitoring Agent (외부 리스크)
│   └─ Approval Router Agent ★
│
├─ Governance Office ★ ─ QA & Fact-Check · Originality · Compliance · Platform Policy Watcher
│                        · FinOps · Revenue Reconciliation · Security · Audit
│
├─ AgentOps Team ★ ─ Agent Reliability · Eval · Agent Lifecycle
│
├─ Content Media Team
│   ├─ Content Director Agent · Brand & Persona Agent ★
│   ├─ Content Research Division (Trend 4 · Keyword 4 · Competitor 4 · Opportunity 4)
│   ├─ Strategic Planning Team (Content Planning · Revenue Planning)
│   ├─ Blog Team (Topic · Writing · Optimization · Publishing)
│   ├─ Tistory Team (Topic · Writing · Image · Publishing)
│   ├─ Youtube Team (Topic · Script · Video Generation · Thumbnail · Publishing)
│   ├─ Shorts Team (Research · Script · Video · Publishing)
│   └─ Community Team ★ (Comment Moderation · Audience Insight)
│
├─ Traffic Team (SEO · Digital PR[구 Backlink] · Social Distribution · Community Marketing)
├─ Affiliate Team (Offer Research · Offer Ranking · Landing Page · Conversion · Lead Capture ★)
├─ Analytics Team (Revenue · Traffic · Performance · Forecast · Experiment ★)
├─ Knowledge Team (SOP · Documentation · Memory Curator ★)
└─ Mini PMO (Task Management · Schedule · Risk[내부] · KPI)

★ = v3.0 신설 (19개).  역할 합계 76 = 원본 57 + 신설 19
```

### 6.1 중복 책임 정리 [C3~C6]

| 중복 | v3.0 책임 분리 |
|-----|-------------|
| Risk Monitoring ↔ PMO Risk | Risk Monitoring = **외부**(정책·채널·수익·저작권), PMO Risk = **내부**(일정·병목·Agent 장애) |
| Performance Analytics ↔ KPI | KPI = **측정·스코어 산출**, Performance Analytics = **원인 분석·개선 제안** |
| SEO Agent ↔ Blog Optimization ↔ SEO Opportunity | SEO = 기술 SEO·사이트 단위, Blog Optimization = 글 단위, SEO Opportunity = 키워드 기회 발굴 |
| Goal ↔ Revenue Planning ↔ Forecast | Goal = 목표 분해, Revenue Planning = 자원 배분·ROI, Forecast = 통계 예측(입력 제공) |

### 6.2 Role과 Worker [C1]
- **Role(역할)** = 직무기술서. 76개 전부 정의(`config/agents.yaml`).
- **Worker(가동 인스턴스)** = 실제 실행 단위. 초기에는 1 Worker가 여러 Role 겸직.
- 가동 계획: Phase 1 **12 Worker** → Phase 2 **24** → Phase 3 **40** → Phase 4 겸직 해소.

---

## 7. 부서별 업무 (원본 + 보완)

> 원본에 정의된 업무는 그대로 유지하고, **[보완]** 항목만 추가로 기재한다. 각 Agent의 입력·출력·권한·KPI 전체는 문서 03 및 `config/agents.yaml`.

### 7.1 CEO
- **원본:** 최종 승인 / 사업 방향 / 목표 설정 / KPI 승인 / 투자 승인 / 보고서 검토
- **[보완] R3 결재 대상** [G1]: 월 목표·KPI, 신규 채널·니치·수익원, 월 예산·5만원 초과 단건 지출·신규 구독, 계정 개설·제휴 가입·약관 동의·개인정보 수집 개시, 정책 분쟁 대응 방침, YMYL 게시, 브랜드 가이드 변경, Agent 가동·휴면·자율도 상향, 모델·프롬프트 대규모 변경, Phase 전환, **채널별 초기 30건 게시물**
- **[보완] 위임 불가 업무** [C10]: 4.2 원칙 7 참조
- **[보완] 시간 예산** [G36]: 일 30분(07:30 보고 5분 + 결재 25분), 주간 20분, 월간 60분

### 7.2 CEO Assistant Office
| Agent | 원본 업무 | [보완] |
|------|---------|------|
| Daily Briefing | 매일 보고서, 매출·트래픽·Agent 성과·리스크 보고 | 비용·순이익(추정/확정 분리), 결재 대기 목록, 수치는 원장 SQL에서 산출 |
| Goal Management | 월/주/일 목표, 실적 분석 | 채널·유형 단위 분해, 갭 원인 설명 |
| Risk Monitoring | 채널·수익 감소·애드센스·정책 위반 탐지 | 저작권 클레임, 계정 제재 감시, R4 발동 |
| ★Chief of Staff | — | 일일 계획 승인(R1), 팀 간 조정, 결재 요청서 작성, 사고 대응 지휘 |
| ★Approval Router | — | 결재 등급 판정, 자동결재, 결재함·SLA·무응답 기본 동작 처리 |

### 7.3 Governance Office ★ (신설 전체) [G5~G14, G15~G18, G26]
| Agent | 업무 |
|------|-----|
| QA & Fact-Check | 모든 외부 게시물 사실·수치·출처·링크 검증 (하드 게이트) |
| Originality | 자사/경쟁 유사도, 템플릿 반복도, 고유 가치 요소 검사 (하드 게이트) |
| Compliance | 대가성 문구 위치, AI 고지·합성콘텐츠 공개, 라이선스 증빙, 금칙어, YMYL (하드 게이트) |
| Platform Policy Watcher | 플랫폼 정책·법령 변경 감시 → SOP 개정 요청 |
| FinOps | 비용 태깅, 예산 계층 관리, 이상 지출 정지, 세무 캘린더 |
| Revenue Reconciliation | 추정 vs 확정 vs 지급 대사 |
| Security | 비밀 스캔, 권한 리뷰, 프롬프트 인젝션 탐지 |
| Audit | 감사 로그 무결성, R1 자동결재 5% 샘플 재검토, 형식적 결재 탐지 |

### 7.4 AgentOps Team ★ (신설) [G20~G27, G38]
| Agent | 업무 |
|------|-----|
| Agent Reliability | 실패·지연 감지, 재시도, 폴백 모델, 무한루프 차단, 쿼터 관리 |
| Eval | 프롬프트·모델·SOP 변경 시 골든셋 회귀 평가, 카나리 배포 |
| Agent Lifecycle | Agent 생성·온보딩·평가·휴면·재가동 절차 |

### 7.5 Content Media Team
| 팀 | 원본 업무 | [보완] |
|---|---------|------|
| Content Director | 생산량·생산성·품질·병목 | 채널별 생산 캘린더, QA 1차 통과율 관리 |
| ★Brand & Persona | — | 니치·톤·비주얼 가이드(버전관리), 금지 주제 [G30] |
| Research Division | 트렌드·키워드·경쟁·기회 조사 | 출력 표준 = **기회 카드**(주제·근거 데이터·수요·경쟁·수익 연결·정책 리스크) |
| Strategic Planning | 콘텐츠 결정, 매출 계획·ROI | 콘텐츠별 수익 가설, 일일 백로그(R1) |
| Blog / Tistory | 주제·작성·최적화·이미지·발행 | 출처 2개 이상, 고유 가치 섹션, 대가성 문구 블록, 이미지 라이선스 메타, 티스토리는 발행 패키지 → 사람 1클릭 |
| Youtube | 주제·대본·영상·썸네일·업로드 | 주간 사이클, 합성콘텐츠 공개 설정, 설명란 첫 줄 대가성 문구, 업로드 R3(초기) |
| Shorts | 트렌드·대본·제작·업로드 | 반복 템플릿 금지, 일 1~2편 |
| ★Community | — | 댓글 분류·답글 초안(게시 권한 없음), 시청자 니즈 추출 [G33] |

### 7.6 Traffic Team
| Agent | 원본 | [보완] |
|------|-----|------|
| SEO | 검색엔진 최적화 | 기술 SEO, Search Console 색인 관리 |
| Backlink → **Digital PR** | 백링크 구축 | **링크 구매·교환·자동 댓글 링크 금지**(Google 링크 스킴). 인용 가치 자료 제작으로 자연 인용 유도 |
| Social Distribution | SNS 확산 | 공식 API만, 대가성 표기 |
| Community Marketing | 커뮤니티 홍보 | 커뮤니티 규칙 준수, 다계정·도배 금지, **R3** |

### 7.7 Affiliate Team
| Agent | 원본 | [보완] |
|------|-----|------|
| Offer Research | CPA·제휴 조사 | 승인 조건·금지 홍보 방식·쿠키 기간 수집 |
| Offer Ranking | 수익 순위 | 정책 리스크 가중치 반영 |
| Landing Page | 랜딩 생성 | 과장광고·허위후기 금지 |
| Conversion | 전환 최적화 | Experiment Agent와 A/B |
| ★Lead Capture | — | 이메일 구독 폼, 개인정보 수집 동의·목적·보관기간 [G34] |

### 7.8 Analytics / Knowledge / Mini PMO
| 팀 | 원본 | [보완] |
|---|-----|------|
| Analytics | 매출·유입·성과·예측 | **콘텐츠 단위 손익**, ★Experiment Agent(A/B 설계·판정) [G32] |
| Knowledge | SOP·문서화 | SOP·프롬프트 **Git 버전관리 + PR 결재** [G25], 결정 로그, ★Memory Curator(실수·성공 패턴 → 지식베이스) [G22] |
| Mini PMO | 업무 생성·분배, 일정·지연, 병목·성과저하, KPI·평가 | **워크플로 엔진 기반 상태머신**, 할당 점수 함수, Progress Ledger(진전 없음 감지) [G20, G21] |

---

## 8. 결재 체계 [보완 — G1~G4]

| 등급 | 명칭 | 결재권자 | 대상 | 무응답 시 |
|-----|-----|--------|-----|---------|
| R0 | 내부 작업 | 없음 | 리서치·분석·초안 | — |
| R1 | 표준(후결) | Approval Router | 승인된 템플릿 + 2선 전부 통과한 게시물, 일일 계획 | — |
| R2 | 팀장 결재 | Lead Agent + Chief of Staff | 신규 주제군, 롱폼 업로드(Phase 3+), 소액 추가비용 | 2시간 후 Chief of Staff 대결 |
| R3 | CEO 결재 | CEO | §7.1 목록 | 게시: 보류(48h 만료) / 지출: 자동반려 / 전략: 현행 유지 |
| R4 | 긴급 선조치 | 자동 + CEO 통보 | 정책 위반 게시물 비공개, 예산 폭주 정지, 토큰 폐기, Kill Switch | 조치 유지 |

- 반려 사유 코드: `R-QUALITY / R-STRATEGY / R-COST / R-RISK / R-TIMING / R-OTHER`, 재상신 1회, 동일 사유 30일 내 3회 → SOP 개정 업무 자동 생성. [G4]
- 상세 규칙: `config/approval_matrix.yaml`

---

## 9. 일일 업무 플로우 (v3.0) [C2 반영]

| 시각 | 원본 | v3.0 |
|-----|-----|-----|
| 00:30 | — | 전일 수익·비용 데이터 마감 |
| 05:00 | Research Agent 전체 시작 | 동일 → 기회 카드 |
| 06:00 | Planning — 오늘 작업 생성 | 동일 + **R1 자동결재**(예산·용량 범위) |
| 07:00 | Blog·Youtube·Shorts 작업 | Blog·Tistory·Shorts 제작 (롱폼은 **주간 사이클**) |
| **07:30** | (원본 KPI 08:00) | **CEO Daily Brief + 결재함** |
| 09:00 | — | 2선 검사(QA·Originality·Compliance) |
| 11:00 | 게시 및 등록 | **결재 완료분만** 게시 + 게시 직전 최종 체크 |
| 13:00 | SEO, SNS 배포 | 동일 (공식 API) |
| 15:00 | 제휴상품 등록 | 동일 + 링크 유효성·대가성 표기 확인 |
| 18:00 | 성과 측정 | D+1 / D+7 / D+30 |
| 20:00 | KPI 분석 | Agent 스코어카드·이상 탐지 |
| 21:00 | 대표 보고서 생성 | **초안**(익일 07:30 최종) |
| 22:00 | — | 반성·백업 |
| 상시 | — | Risk·Security·FinOps·Reliability 감시 → R4 |

주간: 월 08:00 Weekly Review(R3: 다음 주 계획) / 월간: 매월 3일 Monthly Report(R3: 다음 달 목표·예산)

---

## 10. 보고 체계 (v3.0) [C9]

**원본:** Worker → Team Lead → Content Director → Mini PMO → CEO Assistant → CEO

**v3.0:**
```
모든 Agent ──구조화 기록──▶ Task Ledger / Metrics DB (단일 진실 공급원)
                               ├─▶ Team Lead 대시보드 (팀 관리)
                               ├─▶ PMO 진행 원장 (지연·병목)
                               └─▶ Daily Briefing ──▶ CEO (수치는 SQL, 해설은 LLM)
예외(지연·실패·목표미달·리스크)만 단계별 상향, R4는 즉시 CEO 푸시
```

---

## 11. 운영 인프라 [보완 — G20~G28]

| 구성 | 내용 |
|-----|-----|
| 워크플로 엔진 | 스케줄·상태머신·재시도·타임아웃 (LLM이 아닌 코드) |
| Task Ledger / Progress Ledger | 업무 원장 + 상태 이력 |
| LLM Gateway | 모델 라우팅(S/M/L), 비용 태깅, 캐싱, 폴백, 예산 차단 |
| 도구 계층(MCP) | 플랫폼 API·생성 도구·Analytics, 비밀은 도구 서버만 보유 |
| 데이터 | PostgreSQL(원장·KPI·비용), 벡터DB(아카이브·지식), 오브젝트 스토리지(자산·백업), Git(프롬프트·SOP·설정) |
| CEO 인터페이스 | 메신저 결재봇 + 웹 대시보드 + Kill Switch |
| 관측성 | 호출 트레이싱, 비용·지연·실패 대시보드 |
| 평가 | 골든셋, 회귀 테스트, 카나리 |
| 보안 | Secret Manager, 2FA, 1회용 결재 토큰, 권한 리뷰 |
| 백업 | 콘텐츠 원본·자산 자체 저장, 플랫폼 정지 시 이전 가능 [G27] |

---

## 12. 컴플라이언스 기준 [보완 — G10~G14]

| 항목 | 기준 |
|-----|-----|
| 대가성 표시 | 게시물마다 제목 또는 본문 첫 문단 이전에 "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다." 등 명확한 문구. 영상은 설명란 첫 줄 + 영상 내 고지 |
| AI 활용 고지 | 블로그·영상에 AI 활용 사실 고지, YouTube 사실적 합성 콘텐츠 공개 설정. 한국 AI 기본법·시행령 동향 분기 점검 |
| 저작권 | 자체 생성 또는 상업 라이선스 자산만, 자산별 라이선스 메타데이터 보관 |
| 플랫폼 약관 | 공식 API 우선, 다계정·트래픽 조작·링크 스킴 금지 |
| YMYL | Level 0에서는 회피, 불가피 시 R3 |
| 개인정보 | 리드 수집 시 동의·목적·보관기간 고지, 암호화 |
| 세무 | 사업자등록, 부가세·종합소득세 신고, 증빙 자동 정리, 세무사 연계 [G18] |

---

## 13. 리스크 관리 [보완]

32개 리스크(치명 13개)와 대응 Agent·통제·지표는 [문서 05](05_리스크_분석_및_해결_Agent.md). 치명 리스크 요약:

| 리스크 | 대응 Agent |
|-------|----------|
| YouTube 대량생산 콘텐츠 수익화 제외 / Google 대량 페이지 스팸 판정 | Originality, Brand & Persona, SEO |
| 대가성 미표기 / 저작권 / 약관 위반 | Compliance, Platform Policy Watcher |
| LLM 환각 / 독창성 부족 | QA & Fact-Check, Brand & Persona |
| Agent 업무 완수율 / 비용 폭주 | Orchestrator·Reliability / FinOps |
| 프롬프트 인젝션 | Security |
| 수익 지연 / 목표 과대 | Goal Management, Forecast, Chief of Staff |
| CEO 결재 병목·형식화 | Approval Router, Audit |

---

## 14. 단계 전환 조건 (Stage-Gate) [G35]

| Gate | 시점(목표) | 핵심 조건 |
|-----|---------|---------|
| Gate 0 | W4 | 사업자등록, 니치 2개, 오케스트레이터 결정, 예산 승인, 골든셋 |
| Gate 1 | M2 | 업무 성공률 ≥ 90%, CEO ≤ 30분/일, 사고 0, 원가 추적 100%, 색인율 ≥ 70% |
| Gate 2 | M4 | 첫 확정 수익, R1 비율 ≥ 50%, 치명 사고 0 |
| Gate 3 | M8± | 월 순이익(확정) 300만원 3개월 연속, 비용/매출 ≤ 30% |
| Level 1 | — | 순이익 1,000만원 3개월 연속 **또는** 300만원 6개월 + 리드 5,000명, R1 ≥ 70%, 성공률 ≥ 95%, 2분기 치명 사고 0, Level 1 사업계획 R3 |

**중단 기준(Kill Criteria):** 니치 8주 하위 성과 → 피벗(R3), 채널 6개월 무수익·진척 미달 → 휴면, 누적 지출 상한 도달 → 프로젝트 재심사.

---

## 15. 최종 목표 (원본 정정)

**원본:** 월 순이익 3,000만원 달성 → Level 1 진입 → Sales HQ / Development HQ / PMO HQ / DevOps HQ 신설 → AI Agency로 진화

**v3.0:**
1. Level 0: Gate 3 달성 → 운영 안정 (1차 목표)
2. **Level 1 진입 → Media HQ 신설** (뉴스레터·전자책·교육·디지털상품) [C12]
3. Sales / PMO / Development / DevOps HQ는 **Level 3(Web Agency)** 에서 신설 (누적 성장 모델과 일치)
4. 최종: AI Agency Group → Commerce → Manufacturing → Investment Group (원본 누적 성장 모델 유지)

---

## 16. 누적 성장 모델(v2.0) 보완 사항

원본 Part B의 철학(사업 추가·누적, Agent 제거 금지)은 유지하고, 다음을 보완한다.

| 항목 | 보완 |
|-----|-----|
| Level 전환 | 각 Level마다 Stage-Gate 정의(재무·자동화·안정성·자산·CEO 시간) |
| Agent 수 | "Level별 Agent 수"는 **역할 수** 기준, 가동 Worker는 별도 관리 |
| 공통 플랫폼 | Governance Office·AgentOps·Approval Router·원장은 **그룹 공통 플랫폼**으로 모든 HQ가 공유 |
| HQ 간 협업 | Level 2+에서 A2A 등 Agent 간 표준 프로토콜로 HQ 간 업무 위임 |
| 신사업 리스크 | 구매대행(관세·통관·소비자보호), 웹 에이전시(계약·하자보수), 커머스(전자상거래법·CS), 제조(제조물책임) 등은 **Level 진입 전 Compliance 확장 필수** |
| 사람 필요 영역 | 고객 계약·영업 미팅·제조 품질 등 사람 판단 영역을 Level별로 정의 |
| 고객 흐름 | Level 0부터 리드·고객 데이터를 CRM에 누적(동의 기반) |

---

## 부록 A. Gap 반영 추적표 (G1~G38)

| Gap | 항목 | 반영 위치(본 문서) |
|-----|-----|---------------|
| G1 | 결재 대상 정의 | §7.1, §8 |
| G2 | 위임전결 | §8, 원칙 8·17 |
| G3 | 결재 SLA·기본값 | §8 |
| G4 | 반려 루프 | §8 |
| G5 | 감사 로그 | 원칙 13, §7.3 Audit, §11 |
| G6 | 최소 권한 | 원칙 14, §11 |
| G7 | Kill Switch | 원칙 15, §8 R4 |
| G8 | QA/팩트체크 | 원칙 9·10, §7.3 |
| G9 | 독창성 | 원칙 11, §7.3 |
| G10 | 광고 표시 | §12 |
| G11 | AI 생성물 표시 | §12 |
| G12 | 저작권 | §12 |
| G13 | 플랫폼 약관 | 원칙 16, §12 |
| G14 | YMYL | §12 |
| G15 | 비용 회계 | §3.1, §7.3 FinOps |
| G16 | 예산 한도 | 원칙 12 |
| G17 | 수익 대사 | §3.1, §7.3 |
| G18 | 세무·사업자 | 원칙 7, §12 |
| G19 | 현금흐름 | §3.4 |
| G20 | 오케스트레이션 | §7.8, §11 |
| G21 | 업무 원장 | §10, §11 |
| G22 | 메모리·지식 | §7.8 Memory Curator, §11 |
| G23 | 관측성 | §11 |
| G24 | 평가 | §7.4 Eval, §11 |
| G25 | 버전 관리 | §7.8 |
| G26 | 보안 | §7.3 Security, §11 |
| G27 | 장애·백업 | §7.4, §11 |
| G28 | 플랫폼 API 제약 | §2, 원칙 16 |
| G29 | 니치 전략 | §2 운영 규칙 |
| G30 | 브랜드 가이드 | §7.5 Brand & Persona |
| G31 | 수익화 승인 요건 | §2 |
| G32 | 실험 체계 | §7.8 Experiment |
| G33 | 댓글 관리 | §7.5 Community |
| G34 | 리드 자산화 | §2, §7.7 Lead Capture |
| G35 | Stage-Gate | §3.3, §14 |
| G36 | CEO 시간 예산 | §7.1 |
| G37 | 외부 전문가 | §12 세무사, 실행가이드 09 §2 |
| G38 | Agent 생애주기 | 원칙 18, §7.4 |

## 부록 B. 모순 해소 추적표 (C1~C12)

| ID | 해소 위치 |
|----|---------|
| C1 Agent 수 | §6.2 |
| C2 보고 시각 | §9 |
| C3~C6 중복 Agent | §6.1 |
| C7 순이익 산식 | §3.1 |
| C8 초기 투자 0원 | §0, §1 |
| C9 보고 단계 | §10 |
| C10 대표 역할 | 원칙 7, §7.1 |
| C11 Level 0 수익원 | §2 |
| C12 Level 1 HQ | §15 |

====================================================
END OF LEVEL 0 GUIDE v3.0
====================================================
