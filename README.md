# AI FIRST AGENCY GROUP — Agent 기반 회사 구성 프로젝트

> 원본 기획서: [`agent ai comapny.txt`](./agent%20ai%20comapny.txt) (Level 0 Operation Guide v1.0 + Cumulative Growth Model v2.0)
>
> 본 저장소는 원본 기획서를 **검토·분석**하고, 국내외 **유사 사례/레퍼런스**와 비교하여 **누락 부분을 보충**하고,
> 프로젝트 수행을 가로막는 **문제 요인과 그 해결 Agent**, 그리고 **완수 보장 구성**까지 포함한 상세 설계 문서 모음이다.
>
> 작성 기준일: 2026-12-15

---

## 핵심 구조 한 줄 요약

**"Agent가 일하고, Agent가 검증하고, Agent가 보고하며, 대표(CEO)는 '예외'와 '돈·계정·법적 책임'에 대해서만 결재한다."**

```
                 ┌──────────────────────────── CEO (사람) ───────────────────────────┐
                 │  결재(승인/반려/보류) · 목표/예산 설정 · 위임불가 업무(계정·세무·법적책임) │
                 └──────────────▲───────────────────────────────▲───────────────────┘
                                │ 결재 요청(예외만)                │ 일일/주간 보고
                 ┌──────────────┴───────────┐        ┌──────────┴───────────┐
                 │ Approval Router Agent     │        │ Daily Briefing Agent │
                 │ (결재 라우팅·자동결재·SLA)   │        │ (CEO 보고서)          │
                 └──────────────▲───────────┘        └──────────▲───────────┘
                                │                               │
   ┌────────────────────────────┴──── Orchestrator / Mini PMO ──┴─────────────────────────┐
   │ Task Board(업무 원장) · 스케줄러 · KPI · 예산(토큰/비용) 한도 · 감사 로그(Audit Log)        │
   └───▲────────────▲─────────────▲──────────────▲──────────────▲──────────────▲──────────┘
       │            │             │              │              │              │
   Research     Content       Traffic        Affiliate      Analytics     ★Governance(신설)
   Division     Production    Team           Team           Team          Compliance/QA/
                (Blog/YT/                                                 FinOps/Security/
                 Shorts)                                                  AgentOps
```

---

## 문서 목록

| # | 문서 | 내용 |
|---|------|------|
| 01 | [원본 기획서 분석 및 갭(누락) 분석](docs/01_원본분석_및_갭분석.md) | 원본 구조 요약, 강점, 내부 모순, 누락 항목 38개 도출 |
| 02 | [유사 사례·레퍼런스 조사 및 분석](docs/02_레퍼런스_사례_분석.md) | MetaGPT·ChatDev·CrewAI·AutoGen/Magentic-One·LangGraph·Paperclip·Anthropic Project Vend·TheAgentCompany 등 + 전자결재/ITIL/DOA |
| 03 | [보완된 Level 0 조직 설계](docs/03_보완_조직설계_Level0.md) | 보완 조직도, 전체 Agent 명세(역할·입력·출력·KPI·권한·도구), MVP(Phase별 가동 Agent) |
| 04 | [업무 할당·결재·관리 프로세스 자동화](docs/04_업무할당_결재_관리_프로세스.md) | 업무 생애주기, 할당 알고리즘, 결재 등급(R0~R4)·위임전결표, 보고 체계, 보고서 템플릿, SLA, 에스컬레이션 |
| 05 | [문제 요인 분석 및 해결 Agent 구성](docs/05_리스크_분석_및_해결_Agent.md) | 6대 영역 32개 리스크 평가, 각 리스크별 대응 Agent·통제·지표 |
| 06 | [프로젝트 완수 보장 구성 및 실행 로드맵](docs/06_프로젝트_수행_구성_로드맵.md) | 기술 아키텍처, 데이터 모델, 예산, 단계별 로드맵(Phase 0~4), Stage-Gate, 완료 정의, Level 1 진입 조건 |
| 07 | [참고 문헌 및 출처](docs/07_참고문헌.md) | 조사에 사용한 출처 목록 |
| 08 | [운영가이드 v3.0 (보완판)](docs/08_AI_FIRST_AGENCY_운영가이드_v3_보완판.md) | 원본 기획서를 문서 01의 누락 38건·모순 12건을 모두 반영해 재작성한 통합 운영 가이드 (Gap 추적표 포함) |
| 09 | [실행가이드 1부 — 공통·사전준비·자동화 구축](docs/09_실행가이드_1부_공통_사전준비_자동화구축.md) | 실행 주체, 사전 준비 체크리스트(PRE-*), 크리티컬 패스, 자동화 구축 16단계(S01~S16), 주차별 계획, 테스트, Go-Live, 트러블슈팅 |
| 10 | [실행가이드 2부 — 역할별 상세](docs/10_실행가이드_2부_역할별_상세.md) | CEO·Builder·세무사 + Agent 76개 역할 + 구축 Agent 5개의 할 일·사전 준비·자동화 단계·KPI, RACI, 가동 순서 |
| 11 | [Claude Agent SDK 구현 요구사항·레퍼런스 분석](docs/11_ClaudeAgentSDK_구현요구사항_레퍼런스분석.md) | SDK 서브에이전트·스킬·훅·커스텀 도구(MCP) 레퍼런스 분석, 설계→SDK 기능 매핑, 구현 요구사항 89개(ID) 목록 |
| 12 | [프레임워크 개발 계획(D0~D16)·누락 점검](docs/12_프레임워크_개발계획_및_누락점검.md) | 단계별 개발 계획과 완료 기준, 문서 01~10 → 구현 점검표, 구현 중 발견한 누락 18건과 보완, 실행 방법 |

## 기계가 읽는 설정 파일 (구현 시작점)

| 파일 | 내용 |
|------|------|
| [`config/agents.yaml`](config/agents.yaml) | Agent 레지스트리(ID, 소속, 상위자, 권한, 도구, KPI, 가동 Phase) |
| [`config/approval_matrix.yaml`](config/approval_matrix.yaml) | 결재 등급·위임전결 규칙·자동결재 조건·SLA·에스컬레이션 |
| [`config/daily_workflow.yaml`](config/daily_workflow.yaml) | 일일 업무 플로우(스케줄·의존관계·품질 게이트) |
| [`config/task_schema.json`](config/task_schema.json) | 업무(Task) 원장 데이터 스키마 |
| [`config/report_templates.md`](config/report_templates.md) | CEO 일일/주간/월간 보고서 및 결재 요청서 템플릿 |
| [`config/tool_permissions.yaml`](config/tool_permissions.yaml) | 추상 권한(`publish:*` 등) → SDK 도구명 매핑, 도구 분류(비신뢰 입력·게시·지출·금지) |
| [`config/runtime.yaml`](config/runtime.yaml) | 현재 Phase, 모델 티어(S/M/L→opus/sonnet/haiku), 예산, 역할별 스킬, 게이트 기준 |

## Claude Agent SDK 구현 (`src/aicompany/`)

문서 11·12의 설계를 Claude Agent SDK(Python)로 구현한 런타임. **잡 1개 = `query()` 1회**, 메인 세션 = Chief of Staff 오케스트레이터.

| 구성 | 파일 | SDK 기능 |
|-----|-----|--------|
| 원장·상태머신·결재·게이트·예산·할당 | `db.py` `state_machine.py` `approval.py` `gates.py` `budget.py` `assignment.py` | 결정론적 코어(LLM 없음) |
| 회사 도구 20개 | `tools.py` | in-process MCP 서버 `mcp__company__*` |
| 거버넌스 훅 | `hooks.py` | PreToolUse/PostToolUse/SubagentStart·Stop (킬 스위치, 결재 토큰, 2-Agent 규칙, 사칭·경로·위임 제한, 감사 해시 체인) |
| 역할 Agent | `agents_factory.py` + `agents/prompts/` | `AgentDefinition` 서브에이전트(Phase 1: 31개 + 메인) |
| SOP | `.claude/skills/*/SKILL.md` (10개) | 스킬 |
| 실행·CEO 인터페이스 | `runner.py` `cli.py` `reports.py` | `ClaudeAgentOptions`, `max_budget_usd`, `dontAsk` |

```bash
pip install -e '.[dev]'
python -m pytest -q                      # 72개 테스트, API 호출 없음
python scripts/check_coverage.py         # 문서↔구현 누락 점검
aicompany init && aicompany run-job production --dry-run --force
aicompany approvals list                 # CEO 결재함
```

실제 실행(`aicompany run-job research`)에는 Anthropic 자격 증명이 필요하고 비용이 발생한다 — 문서 12 D16 절차를 따른다.

---

## 검토 결과 핵심 요약 (Executive Summary)

1. **원본의 방향(대표는 승인만, 사업은 누적, Agent 확장)은 업계 레퍼런스와 일치한다.** MetaGPT의 "SOP를 코드화한 역할 분담", ChatDev의 "회사형 역할 구조", Paperclip의 "조직도·예산·결재를 가진 Agent 회사"가 동일한 사상이다.
2. **그러나 "결재" 자체가 설계되어 있지 않다.** 무엇을, 어떤 기준으로, 언제까지, 누가 결재하는지(위임전결표), 자동결재 조건, 반려 후 처리가 없다 → 문서 04에서 R0~R4 5등급 결재 체계로 보완.
3. **가장 큰 사업 리스크는 '대량 생산' KPI다.** 블로그 일 10건·영상 주제 일 20개 등 물량 KPI는 Google의 *Scaled content abuse* 스팸 정책, YouTube의 *Inauthentic(대량생산·반복) content* 수익화 정책과 정면 충돌한다 → 물량 KPI를 **품질·수익 KPI**로 전환하고 Compliance/Originality Agent를 결재선에 삽입.
4. **통제(Governance) 조직이 없다.** QA, 컴플라이언스(광고표시·저작권·AI표시), 비용 관리(FinOps), 보안(계정·API 키), Agent 운영(AgentOps/관측성) 팀이 누락 → **Governance Office** 신설.
5. **실증 연구는 "완전 자율"을 지지하지 않는다.** CMU TheAgentCompany 벤치마크에서 최고 Agent의 업무 완수율은 약 24~30%, Anthropic Project Vend에서는 Agent 상점이 할인 남발·환각·사칭에 취약했다. Gartner는 2027년까지 Agentic AI 프로젝트 40% 이상이 취소될 것으로 전망 → **사람 결재 + 독립 검증 Agent + 단계적 자율도 상향**이 필수.
6. **원본 내부 불일치:** Level 0 목표 Agent 수(30개) vs 실제 기재 Agent(57개), 보고 시각(08:00 vs 21:00), 중복 Agent(Risk Monitoring ↔ PMO Risk, Performance Analytics ↔ KPI Agent, SEO Agent ↔ Blog Optimization) → 정리.
7. **사람만 할 수 있는 일(위임 불가)** — 사업자등록·세무신고, 플랫폼 계정 본인인증, 결제수단, 법적 책임 — 을 명시하고 CEO의 하루 결재 시간을 **30분 이내**로 설계.
