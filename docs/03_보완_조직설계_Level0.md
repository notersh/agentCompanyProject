# 03. 보완된 Level 0 조직 설계

> 원본 조직(57개 Agent 역할)을 유지하되 ① 중복 정리, ② **Governance Office(통제 조직) 신설**, ③ 결재·운영 필수 Agent 추가,
> ④ "역할(Role)"과 "가동 인스턴스(Worker)"를 분리하여 **Phase별로 단계 가동**한다. (원본 원칙 "Agent 제거 금지"는 유지 — 미가동 역할은 `dormant` 상태)

---

## 1. 설계 원칙

1. **Role ≠ Instance:** Agent 역할(직무기술서)은 원본대로 정의하되, 초기에는 1개의 런타임 Worker가 여러 역할을 겸직(예: Trend Research Worker가 YouTube/Google/Naver/TikTok Trend 역할 겸직).
2. **3선 방어(Three Lines of Defense):** 1선 = 생산 팀(자체 점검), 2선 = Governance Office(QA·Compliance·FinOps), 3선 = Audit(감사 로그 + CEO 주간 샘플링 검토).
3. **보고는 체인이 아닌 원장 집계:** 모든 Agent는 Task Ledger에 결과를 기록하고, 보고서는 원장에서 생성.
4. **모든 Agent는 표준 명세**(ID, 소속, 상위자, 입력, 출력 스키마, 도구 권한, KPI, 결재 등급, 예산)를 가진다 → `config/agents.yaml`.

---

## 2. 보완 조직도 (Level 0 Target)

```
CEO (사람) ─ 최종 결재 · 목표/예산 · 위임불가 업무
│
├─ CEO Assistant Office
│   ├─ Chief of Staff Agent ★신설 (Orchestrator 감독, CEO 대리 판단 초안)
│   ├─ Daily Briefing Agent
│   ├─ Goal Management Agent
│   ├─ Risk Monitoring Agent (외부 리스크: 정책·채널·수익)
│   └─ Approval Router Agent ★신설 (결재 라우팅·자동결재·SLA·결재함)
│
├─ ★Governance Office (신설, 2선 방어)
│   ├─ QA & Fact-Check Agent
│   ├─ Originality Agent (중복·유사도·템플릿 반복 검사)
│   ├─ Compliance Agent (광고표시·AI표시·저작권·YMYL·플랫폼 정책)
│   ├─ Platform Policy Watcher Agent (정책 변경 모니터링)
│   ├─ FinOps Agent (비용·예산·순이익 회계)
│   ├─ Revenue Reconciliation Agent (수익 정산 대사)
│   ├─ Security Agent (비밀·권한·프롬프트 인젝션 탐지)
│   └─ Audit Agent (감사 로그 무결성·샘플링 감사)
│
├─ ★AgentOps Team (신설, Agent 운영/HR)
│   ├─ Agent Reliability Agent (장애 감지·재시도·폴백 모델)
│   ├─ Eval Agent (프롬프트/모델 변경 회귀 평가)
│   └─ Agent Lifecycle Agent (Agent 생성·온보딩·휴면·재가동)
│
├─ Content Media Team
│   ├─ Content Director Agent
│   ├─ Brand & Persona Agent ★신설 (채널 브랜드 가이드·톤·니치 관리)
│   ├─ Content Research Division
│   │   ├─ Trend Research Team: YouTube / Google / Naver / TikTok Trend Agent
│   │   ├─ Keyword Research Team: Longtail / Search Volume / Difficulty / SEO Opportunity Agent
│   │   ├─ Competitor Analysis Team: Blog / YouTube / Shorts Competitor, Revenue Model Agent
│   │   └─ Opportunity Research Team: CPA / Affiliate / Ads Research, Digital Product Agent
│   ├─ Strategic Planning Team: Content Planning Agent, Revenue Planning Agent
│   ├─ Blog Team (Naver/WordPress 등): Topic / Writing / Optimization / Publishing Agent
│   ├─ Tistory Team: Topic / Writing / Image / Publishing Agent
│   ├─ Youtube Team: Topic / Script / Video Generation / Thumbnail / Publishing Agent
│   ├─ Shorts Team: Research / Script / Video / Publishing Agent
│   └─ ★Community Team (신설): Comment Moderation Agent, Audience Insight Agent
│
├─ Traffic Team: SEO Agent, ~~Backlink Agent~~ → Digital PR Agent(명칭·업무 변경), Social Distribution Agent, Community Marketing Agent(정책 준수 범위로 한정)
│
├─ Affiliate Team: Offer Research / Offer Ranking / Landing Page / Conversion Agent, ★Lead Capture Agent(신설: 이메일 리드 수집 → Level 1 뉴스레터 자산)
│
├─ Analytics Team: Revenue Analytics / Traffic Analytics / Performance Analytics / Forecast Agent, ★Experiment Agent(신설: A/B 테스트 설계·판정)
│
├─ Knowledge Team: SOP Agent, Documentation Agent, ★Memory Curator Agent(신설: 기억·반성 → 지식베이스)
│
└─ Mini PMO: Task Management Agent, Schedule Agent, Risk Agent(내부 리스크), KPI Agent
```

**합계:** 원본 57 + 신설 19 = **76개 역할**. Phase 1 가동 Worker 12개 → Phase 2: 24개 → Phase 3(Level 0 완성): 40개 내외 (원본 목표 30~40과 부합).

---

## 3. Agent 명세 — 표준 필드 정의

| 필드 | 설명 |
|------|------|
| `id` | 예: `CONT.BLOG.WRITER` |
| `reports_to` | 상위 Agent(Accountable) |
| `inputs` | 받는 업무 유형/데이터 |
| `outputs` | 산출물 스키마(JSON/Markdown) |
| `tools` | 허용 도구(최소권한) — read/write/publish/pay 구분 |
| `approval_level` | 산출물이 거치는 결재 등급(R0~R4, 문서 04) |
| `kpi` | 성과 KPI + 품질 KPI + 비용 KPI |
| `budget` | 일/월 비용 상한(원) |
| `model_tier` | S(고성능 추론) / M(범용) / L(저가 대량) |
| `phase` | 가동 시작 Phase |

---

## 4. Agent 상세 명세

### 4.1 CEO Assistant Office

| Agent | 업무 | 입력 → 출력 | KPI | 결재/권한 | Phase |
|-------|-----|-----------|-----|----------|------|
| **Chief of Staff** ★ | 전체 오케스트레이션 감독, 일일 계획 승인(R1), 우선순위 충돌 조정, CEO 결재 요청서 초안 작성 | Task Ledger, KPI → 일일 계획, 결재 요청서 | 계획 대비 완료율 ≥ 85%, CEO 반려율 ≤ 15% | 팀 간 자원 재배분(R1 범위 내) | 1 |
| **Daily Briefing** | 일일·주간·월간 보고서 생성 (매출·트래픽·비용·순이익·Agent 성과·리스크·결재 대기) | 원장·Analytics → 보고서(템플릿 고정) | 07:30 발송 정시율 100%, 수치 대사 오차 ≤ 2%, CEO 읽기 시간 ≤ 5분 | 읽기 전용 | 1 |
| **Goal Management** | 월→주→일 목표 분해, **채널·팀 단위** 목표 배정, 갭 분석 | CEO 목표, 실적 → 목표표, 갭 리포트 | 목표 대비 실적 편차 원인 설명율 100% | 목표 변경은 R3(CEO) | 1 |
| **Risk Monitoring** | 외부 리스크: 채널 경고·저작권 클레임·수익 급감·애드센스 경고·정책 위반 알림 | 플랫폼 알림, 수익 시계열 → 리스크 티켓 | 탐지 지연 ≤ 6시간, 미탐지 사고 0 | Kill Switch 발동 제안(R4 긴급) | 2 |
| **Approval Router** ★ | 결재 요청 분류(R0~R4), 자동결재 판단(규칙), CEO 결재함 구성, SLA 추적, 리마인드·기본값 처리 | 결재 요청 → 결재 결과/에스컬레이션 | 자동결재 정확도(사후 감사 위반 0), CEO 결재 건수 ≤ 10건/일 | 규칙 범위 내 자동결재 | 1 |

### 4.2 Governance Office ★ (신설)

| Agent | 업무 | 검사 항목 / 출력 | KPI | 권한 | Phase |
|-------|-----|--------------|-----|-----|------|
| **QA & Fact-Check** | 모든 외부 게시물 사전 검수 | 사실 주장 출처 확인, 수치·제품 스펙 검증, 맞춤법, 링크 유효성, 구조 → QA 리포트(pass/fail/수정요청) | 게시 후 오류 신고 ≤ 1%, 검수 처리시간 ≤ 30분 | 게시 차단(하드 게이트) | 1 |
| **Originality** | 독창성 검사 | 자사 기존 글/영상 대본과의 유사도, 경쟁 콘텐츠 유사도, 템플릿 반복도, "고유 관점" 요소 유무 → 점수 | 유사도 임계 초과 게시 0건 | 게시 차단 | 1 |
| **Compliance** | 법·정책 준수 | ① 대가성 문구(제목/첫머리), ② AI 활용 고지·YouTube 합성콘텐츠 공개 설정, ③ 이미지/BGM/폰트 라이선스 증빙, ④ YMYL 주제 플래그, ⑤ 금칙어·과장광고(“무조건”, “100%”), ⑥ 상표·초상권 | 정책 위반 사고 0건 | 게시 차단, R3 에스컬레이션 | 1 |
| **Platform Policy Watcher** | YouTube·Google·네이버·티스토리·쿠팡·CPA 네트워크·법령 변경 감시 | 공식 블로그·도움말 변경 diff → 영향 분석 + SOP 개정 요청 | 정책 변경 인지 ≤ 7일 | SOP 개정 기안 | 2 |
| **FinOps** | 비용 계측·예산 관리 | Agent별 토큰·크레딧·구독비 집계, 예산 소진율, 이상 지출 탐지 → 비용 리포트, 정지 요청 | 예산 초과 0건, 콘텐츠 1건당 원가 추적율 100% | 예산 100% 도달 시 해당 Agent 자동 정지 | 1 |
| **Revenue Reconciliation** | 수익 대사 | 애드센스/애드포스트/쿠팡/CPA 대시보드 추정치 vs 확정·지급액 비교 → 대사표 | 월말 대사 완료 D+5 이내, 차이 원인 100% 설명 | 읽기 전용 | 2 |
| **Security** | 보안 | 비밀 노출 스캔(프롬프트·로그), 권한 과다 점검, 외부 입력(댓글·웹)의 인젝션 패턴 탐지, 계정 로그인 이상 | 비밀 노출 0건 | 토큰 폐기 요청(R4) | 1 |
| **Audit** | 3선 감사 | 감사 로그 무결성, 자동결재 건 무작위 5% 샘플링 재검토 → 감사 리포트 | 주간 감사 리포트 100% | 읽기 전용 | 2 |

### 4.3 AgentOps Team ★ (신설)

| Agent | 업무 | KPI | Phase |
|-------|-----|-----|------|
| **Agent Reliability** | 실패·타임아웃 감지, 재시도 정책, 폴백 모델 전환, 무한루프 탐지(동일 업무 N회 실패) | 업무 실패율 ≤ 5%, MTTR ≤ 2시간 | 1 |
| **Eval** | 프롬프트·모델·SOP 변경 시 골든셋(Golden set) 회귀 평가, 품질 점수 추이 | 변경 후 품질 저하 사고 0 | 2 |
| **Agent Lifecycle** | Agent 생성 요청 → 직무기술서·SOP·평가 통과 → 가동, 저성과 Agent 재교육·휴면 | 신규 Agent 온보딩 ≤ 3일 | 3 |

### 4.4 Content Media Team

| Agent | 업무 (원본 + 보완) | 출력 | KPI (보완) | 결재 | Phase |
|-------|----------------|-----|-----------|-----|------|
| Content Director | 생산량·생산성·품질·병목 관리, **채널별 생산 캘린더** 확정 | 주간 생산 계획 | 계획 달성률, QA 1차 통과율 ≥ 80% | 주간계획 R2 | 1 |
| Brand & Persona ★ | 채널별 니치·톤·비주얼 가이드, 금지 주제, 페르소나 일관성 검사 | 브랜드 가이드(버전관리) | 가이드 위반 0 | 가이드 변경 R3 | 1 |
| Trend Research (4역할 겸직 Worker) | YouTube·Google·Naver·TikTok 트렌드 수집·요약 | **기회 카드**(주제, 근거 데이터, 수요 지표, 경쟁도, 수익 연결 가능성) | 주 10장 이상, 채택률 ≥ 30% | R0 | 1 |
| Keyword Research (4역할) | 롱테일 수집, 검색량, 경쟁도, SEO 기회 점수 | 키워드 시트 | 채택 키워드 30일 노출 성과 | R0 | 1 |
| Competitor Analysis (4역할) | 블로그·유튜브·쇼츠 경쟁 분석, 수익모델 분석 | 경쟁 벤치마크 리포트(주간) | 인사이트 채택 건수 | R0 | 2 |
| Opportunity Research (4역할) | CPA·제휴·광고·디지털상품 조사 | 오퍼 후보 리스트(수수료율, 쿠키기간, 승인조건, 정책 제약) | 채택 오퍼 EPC | R0 | 2 |
| Content Planning | 생산 콘텐츠 결정, 블로그/영상/쇼츠 주제 배정 | 일일 생산 백로그 | 채택 주제 성과 상위 30% 비율 | R1 | 1 |
| Revenue Planning | 매출 계획·ROI·수익 예상, **콘텐츠별 수익 가설** | 수익 계획표 | 예측 대비 실적 오차 | 월계획 R3 | 2 |
| Blog Topic / Writing / Optimization / Publishing | 주제→초안→SEO 최적화(내부링크·태그·스키마)→발행/예약 | 글 패키지(본문, 메타, 이미지 프롬프트, 출처, 대가성 문구) | **일 2~3건(초기)**, QA 통과율 ≥ 90%, 30일 유입/글 | 표준 R1, 신규 주제군 R2 | 1 |
| Tistory Topic / Writing / Image / Publishing | 동일 + 이미지 생성(라이선스 메타 기록) | 동일 | 동일 | 동일 | 2 |
| Youtube Topic / Script / Video Gen / Thumbnail / Publishing | 주제→대본(고유 관점·출처)→영상(나레이션·편집)→썸네일 A/B→업로드(합성콘텐츠 공개 설정, 설명란 대가성 문구) | 영상 패키지 | 주 2~3편, 평균 시청지속률, CTR, 수익화 요건 진척 | **업로드 R2(초기 R3)** | 2 |
| Shorts Research / Script / Video / Publishing | 쇼츠 트렌드·대본·제작·업로드 | 쇼츠 패키지 | 일 1~2편, 시청률·구독 전환 | R1~R2 | 2 |
| Comment Moderation ★ | 댓글 분류(질문/스팸/악성), 답글 초안, 스팸 숨김 | 답글 초안(공개 전 R1 템플릿 / 민감 R2) | 응답률, 악성 노출 시간 | R1~R2 | 3 |
| Audience Insight ★ | 댓글·검색어에서 시청자 니즈 추출 → 기회 카드 | 인사이트 카드 | 채택 수 | R0 | 3 |

### 4.5 Traffic Team (보완)

| Agent | 원본 | 보완 | Phase |
|-------|-----|-----|------|
| SEO Agent | 검색엔진 최적화 | 기술 SEO(사이트맵·색인·속도·구조화데이터), Search Console 모니터링 | 1 |
| ~~Backlink Agent~~ → **Digital PR Agent** | 백링크 구축 | **링크 구매·교환·자동 댓글 링크 금지**(Google 링크 스킴). 인용 가치 있는 자료(통계·가이드) 제작 → 자연 인용 유도 | 3 |
| Social Distribution Agent | SNS 확산 | 공식 API 기반 예약 게시, 플랫폼별 포맷 변환, 대가성 표기 | 2 |
| Community Marketing Agent | 커뮤니티 홍보 | 커뮤니티 규칙 준수 범위에서 **사람 승인 하에** 정보 제공형 참여. 다계정·도배 금지 | 3 |

### 4.6 Affiliate Team (보완)

| Agent | 업무 | 핵심 통제 | Phase |
|-------|-----|---------|------|
| Offer Research | CPA·제휴 프로그램 조사 | 승인 조건, 금지 홍보 방식 수집 | 2 |
| Offer Ranking | EPC·전환율·수수료·정책 리스크로 순위 | 정책 리스크 가중치 | 2 |
| Landing Page | 랜딩 페이지 생성 | 과장광고·허위 후기 금지, 개인정보 수집 시 동의 | 3 |
| Conversion | 전환 최적화 | A/B는 Experiment Agent와 협업 | 3 |
| Lead Capture ★ | 이메일 구독 폼·리드 마그넷 | 개인정보보호법(수집 동의·목적·보관기간) | 3 |

### 4.7 Analytics / Knowledge / Mini PMO

| Agent | 업무 (보완) | Phase |
|-------|-----------|------|
| Revenue Analytics | 채널·콘텐츠·오퍼별 매출, **콘텐츠 단위 손익(매출 − 원가)** | 1 |
| Traffic Analytics | 유입 경로·검색어·리텐션 | 1 |
| Performance Analytics | Agent 성과 **원인 분석**·개선 제안 (측정은 KPI Agent) | 2 |
| Forecast | 30/90일 매출·순이익 예측, 목표 달성 확률 | 2 |
| Experiment ★ | A/B 설계, 표본수 계산, 판정(통계적 유의성) | 3 |
| SOP Agent | SOP 작성·개정(Git PR 형태), 결재 후 배포 | 1 |
| Documentation Agent | 산출물·의사결정 기록(Decision Log), 검색 가능 아카이브 | 1 |
| Memory Curator ★ | 각 Agent 실수·성공 패턴 → 지식베이스, 주간 반성 리포트 | 2 |
| Task Management | 업무 생성·분배(문서 04 할당 알고리즘) | 1 |
| Schedule | 일정·지연 관리, SLA 타이머 | 1 |
| Risk (PMO) | 내부 리스크: 병목·지연·성과 저하·Agent 장애 연계 | 1 |
| KPI | KPI 측정·Agent 평가(스코어카드) | 1 |

---

## 5. Phase별 가동 Worker (MVP 전략)

> 원본 원칙 "Agent 제거 금지"와 비용 효율을 동시에 만족하기 위해, **역할은 모두 정의하되 가동은 단계적**으로 한다.

### Phase 1 (M1~M2) — 12 Workers: "블로그 1채널 + 결재 체계 검증"
1. Orchestrator(Mini PMO: Task·Schedule·KPI·Risk 겸직, 워크플로 엔진 기반)
2. Chief of Staff + Approval Router (겸직)
3. Daily Briefing + Goal Management (겸직)
4. Trend & Keyword Research (8역할 겸직)
5. Content Planning + Content Director (겸직)
6. Blog Writer (Topic·Writing 겸직)
7. Blog Optimizer & Publisher (Optimization·Publishing·SEO 겸직)
8. QA & Fact-Check
9. Compliance + Originality (겸직)
10. FinOps + Security (겸직)
11. Analytics (Revenue·Traffic 겸직)
12. Knowledge (SOP·Documentation 겸직)

### Phase 2 (M3~M4) — 24 Workers: "+ 티스토리 + 쇼츠 + 제휴"
Tistory 팀(2), Shorts 팀(3), Affiliate(Offer Research·Ranking 2), Risk Monitoring, Platform Policy Watcher, Revenue Reconciliation, Agent Reliability, Eval, Competitor Analysis, Memory Curator, Brand & Persona 추가.

### Phase 3 (M5~M8) — 40 Workers: "+ 롱폼 YouTube + 트래픽·전환 고도화"
YouTube 팀(5), Social Distribution, Digital PR, Community Team(2), Landing Page, Conversion, Lead Capture, Experiment, Forecast, Performance Analytics, Audit, Agent Lifecycle 추가.

### Phase 4 (M9~) — Level 0 완성·스케일
역할별 Worker 분리(겸직 해소), 채널 수 확대(니치당 1채널 원칙), Level 1 준비(Media HQ 설계).

---

## 6. 원본 대비 변경 요약

| 구분 | 내용 |
|------|-----|
| 유지 | 원본 57개 역할 전부, 일일 리듬, CEO 승인 원칙, 누적 성장 |
| 변경 | Backlink → Digital PR, KPI를 산출량 → 성과·품질로, 보고 체인 → 원장 집계, Risk/KPI/SEO 중복 책임 분리 |
| 신설 | Governance Office(8), AgentOps(3), Chief of Staff, Approval Router, Brand & Persona, Community(2), Lead Capture, Experiment, Memory Curator = 19 |
| 가동 방식 | Role/Worker 분리, Phase별 12 → 24 → 40 |
