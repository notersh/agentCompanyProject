# 11. Claude Agent SDK / Claude Code 구현 — 레퍼런스 분석 및 구현 요구사항 목록

> **목적:** 문서 01~10의 설계를 **Claude Agent SDK(Python) + Claude Code의 서브에이전트·스킬·훅·커스텀 도구(MCP)** 로 구현할 때 필요한 것을 레퍼런스로 확인하고, 문서별 요구사항을 프레임워크 기능에 대응시킨 **구현 요구사항 목록(목차)** 을 만든다.
> **기준 버전:** `claude-agent-sdk` 0.2.172 (Python, 번들 CLI Claude Code 2.1.347) — 본 저장소 구현 시점에 설치·검증한 버전.
> **다음 문서:** [12_프레임워크_개발계획_및_누락점검.md](12_프레임워크_개발계획_및_누락점검.md) (단계별 개발 계획과 누락 점검), 구현 코드는 `src/aicompany/`.

---

## 목차

1. 조사한 레퍼런스
2. 프레임워크 핵심 개념 정리 (검증된 API)
   - 2.1 query / ClaudeAgentOptions
   - 2.2 서브에이전트(AgentDefinition)
   - 2.3 스킬(SKILL.md)
   - 2.4 훅(HookMatcher)
   - 2.5 커스텀 도구(in-process MCP 서버)
   - 2.6 권한(Permission) 계층
   - 2.7 예산·모델·세션
3. 설계 요소 → 프레임워크 기능 매핑 원칙
4. 구현 요구사항 목록 (문서별, ID 부여)
5. 프레임워크로 구현하지 않는 것(외부 구성요소)
6. 프레임워크 제약·주의사항과 대응
7. 구현 산출물 디렉터리 구조

---

## 1. 조사한 레퍼런스

| # | 레퍼런스 | 확인 내용 |
|---|---------|---------|
| R1 | Agent SDK — Subagents (`code.claude.com/docs/en/agent-sdk/subagents`) | `agents` 옵션의 `AgentDefinition`(description·prompt·tools·disallowedTools·model·skills·mcpServers·maxTurns·effort·permissionMode), `Agent` 도구로 호출, 컨텍스트 격리, 서브에이전트는 부모 대화·시스템 프롬프트를 받지 않음, 깊이·동시성·예산 상한(`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`, `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, `max_budget_usd`) |
| R2 | Agent SDK — Skills (`.../agent-sdk/skills`) | 스킬은 `.claude/skills/<name>/SKILL.md` 파일로만 정의(프로그래밍 등록 API 없음), `setting_sources`에 `"project"` 필요, `skills` 옵션(목록/`"all"`/`[]`)은 **컨텍스트 필터이지 샌드박스가 아님**, 서브에이전트에는 `AgentDefinition.skills`로 사전 로드 |
| R3 | Agent SDK — Hooks (`.../agent-sdk/hooks`) | 이벤트(PreToolUse·PostToolUse·PostToolUseFailure·UserPromptSubmit·Stop·SubagentStart·SubagentStop·PreCompact·Notification·PermissionRequest), `HookMatcher(matcher, hooks, timeout)`, MCP 도구 매처 `^mcp__`, PreToolUse 출력 `hookSpecificOutput.permissionDecision`(allow/deny/ask/defer)·`permissionDecisionReason`·`updatedInput`, 여러 훅의 결정 우선순위 **deny > defer > ask > allow**, 비동기 훅 `async_` |
| R4 | Agent SDK — Custom tools (`.../agent-sdk/custom-tools`) | `@tool(name, description, schema)` + `create_sdk_mcp_server`, 도구 이름 `mcp__{server}__{tool}`, 반환 `{"content":[...], "is_error": bool}`, 핸들러 예외는 에러 결과로 변환(루프 지속), Python은 `structuredContent` 미전달 |
| R5 | 설치된 SDK 소스(`claude_agent_sdk/types.py`) 직접 확인 | `PreToolUseHookInput`에 `agent_id`/`agent_type`(서브에이전트 내부 호출일 때만), `tool_name`, `tool_input`; `ClaudeAgentOptions` 필드: `tools`, `allowed_tools`, `disallowed_tools`, `mcp_servers`, `agents`, `hooks`, `skills`, `setting_sources`, `max_budget_usd`, `max_turns`, `model`, `fallback_model`, `effort`, `can_use_tool`, `cwd`, `env`, `task_budget` 등 |
| R6 | Anthropic Project Vend (문서 02 §1.5) | 동일 모델 상호 감독의 맹점 → 검수 서브에이전트는 **다른 모델 별칭** 사용, 규칙은 코드로 강제 |
| R7 | LangGraph interrupt / ITIL / 전자결재 (문서 02) | 결재 대기 상태의 **영속화 후 재개** → SDK 세션을 붙잡지 않고 원장(DB)에 상태 저장, 결재 후 새 작업으로 재개 |
| R8 | Paperclip (문서 02 §1.3) | 예산 상한·티켓·결재 게이트 → SDK `max_budget_usd` + 원장 + 결재 도구 |

---

## 2. 프레임워크 핵심 개념 정리 (검증된 API)

### 2.1 `query()` / `ClaudeAgentOptions`
```python
from claude_agent_sdk import query, ClaudeAgentOptions, AgentDefinition, HookMatcher, tool, create_sdk_mcp_server
async for message in query(prompt="...", options=ClaudeAgentOptions(...)):
    ...  # AssistantMessage / UserMessage / SystemMessage(init) / ResultMessage(total_cost_usd, session_id)
```
- 하나의 `query()` = 하나의 세션(작업 실행 단위). 본 프로젝트에서는 **일일 플로우의 잡(job) 1개 = query 1회**로 매핑.
- 메인 에이전트(Orchestrator 역할)가 `Agent` 도구로 서브에이전트(역할 Agent)를 호출.

### 2.2 서브에이전트 — `AgentDefinition`
| 필드 | 본 프로젝트 사용 |
|-----|---------------|
| `description` | 역할 설명(언제 호출할지) — agents.yaml `name`·팀·업무에서 생성 |
| `prompt` | 역할 시스템 프롬프트 — 공통 골격(문서 09 S07) + `agents/prompts/<ID>.md` |
| `tools` | 역할별 허용 도구(최소 권한) — agents.yaml `tools`(추상 권한) → 실제 도구명 매핑 |
| `disallowedTools` | 외부 입력 처리 역할에서 게시·지출 도구 제거 |
| `model` | 모델 티어 S/M/L → `opus`/`sonnet`/`haiku` 별칭 (작성자≠검수자 모델 보장) |
| `skills` | 역할이 사용하는 SOP 스킬 사전 로드 |
| `maxTurns`, `effort` | 무한 루프 방지, 역할 난이도별 추론 강도 |

### 2.3 스킬 — `.claude/skills/<name>/SKILL.md`
- **SOP as Code(문서 02 P1)** 의 구현체. 프런트매터 `name`, `description` + 본문(절차·체크리스트·출력 스키마).
- 로드: `setting_sources=["project"]`, 메인 세션은 `skills=[...]`, 서브에이전트는 `AgentDefinition.skills=[...]`.
- 주의: 필터일 뿐 보안 경계가 아님 → 비밀 금지, 강제는 훅·도구에서.

### 2.4 훅 — `hooks={"PreToolUse": [HookMatcher(matcher=..., hooks=[cb])]}`
- 콜백 시그니처: `async def cb(input_data, tool_use_id, context) -> dict`
- 차단: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "..."}}`
- **거버넌스 하드 가드레일의 핵심 위치**: 킬 스위치, 결재 토큰, 예산, 2-Agent 규칙, 역할별 도구 허용목록, 감사 로그.

### 2.5 커스텀 도구 — in-process MCP 서버
- 원장·결재·게이트·게시·알림 기능을 `@tool`로 노출 → 이름 `mcp__company__<tool>`.
- 상태 전이·결재 판정·규칙 검사 등 **결정론적 로직은 도구 내부 코드**(LLM 아님, 문서 09 §2.3).

### 2.6 권한 계층 (3중 방어)
| 계층 | 수단 | 역할 |
|-----|-----|-----|
| 가용성 | `tools`(메인), `AgentDefinition.tools`(서브) | 역할이 아예 볼 수 없는 도구 제거 |
| 사전 승인 | `allowed_tools` | 회사 MCP 도구 자동 승인(무인 운영) |
| 강제 | `PreToolUse` 훅 | 런타임 조건(토큰·예산·킬스위치·오염 여부) 검사 후 deny |

### 2.7 예산·모델·세션
- `max_budget_usd`: 잡 단위 비용 상한(초과 시 `error_max_budget_usd`) → FinOps 예산 계층의 최하위 집행점.
- `ResultMessage.total_cost_usd` → 원장 `cost_ledger` 기록.
- `fallback_model` → 문서 05 C3(모델 장애) 대응.
- 서브에이전트 깊이/동시성: `env={"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1", "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "4"}`.

---

## 3. 설계 요소 → 프레임워크 기능 매핑 원칙

| 설계 요소(문서) | 구현 수단 | 이유 |
|--------------|---------|-----|
| Agent 역할 76개 (03, agents.yaml) | **서브에이전트**(`AgentDefinition`)를 agents.yaml에서 생성 | 역할별 프롬프트·도구·모델 분리, 컨텍스트 격리 |
| Orchestrator / Chief of Staff (04) | **메인 에이전트**(query의 시스템 프롬프트) | 서브에이전트 위임 주체 |
| SOP·체크리스트 (02 P1, 09 S07) | **스킬** | 절차를 파일로 버전관리, 역할에 사전 로드 |
| 하드 가드레일(결재·예산·킬스위치·권한) (04, 05) | **훅** + 도구 내부 검사 | LLM이 우회 불가 |
| 원장·상태머신·결재 규칙·게이트 규칙 (04, 09 S03~S10) | **커스텀 MCP 도구** + Python 코어 | 결정론·감사 가능 |
| 일일 스케줄 (daily_workflow.yaml) | **외부 스케줄러**(cron/systemd) → `aicompany run-job <id>` | SDK는 스케줄러가 아님 |
| CEO 결재 인터페이스 (04 §5.4) | **CLI**(`aicompany approvals ...`) → 이후 메신저 봇 | 사람 인터페이스는 SDK 밖 |
| 보고서 수치 (04 §5.2) | **SQL(코어)** → 해설만 Daily Briefing 서브에이전트 | 수치 환각 방지 |

---

## 4. 구현 요구사항 목록 (ID 부여)

> 형식: **ID / 요구사항 / 출처 문서 / 구현 수단 / 구현 위치**. 구현 위치는 본 저장소의 실제 파일이다. 상태는 문서 12 §4 점검표에서 관리한다.

### 4.1 구성·설정 (CFG)
| ID | 요구사항 | 출처 | 수단 | 위치 |
|----|--------|-----|-----|-----|
| CFG-01 | agents.yaml 로드·검증(ID 유일, reports_to 유효, phase·tier 값) | 03, config | 코어 | `src/aicompany/config.py` |
| CFG-02 | approval_matrix.yaml 로드·규칙 평가 | 04 §4 | 코어 | `config.py`, `approval.py` |
| CFG-03 | daily_workflow.yaml 로드, 잡 정의 조회 | 04 §8 | 코어 | `config.py`, `runner.py` |
| CFG-04 | 추상 권한(`publish:*` 등) → 실제 도구명 매핑표(+도구 분류: 비신뢰 입력·게시·지출·킬스위치 차단·금지) | 03, 09 S06 | 설정 | `config/tool_permissions.yaml` |
| CFG-05 | 모델 티어(S/M/L) → 모델 별칭 매핑, 운영 Phase 설정 | 05 C2, 09 S05 | 설정 | `config/runtime.yaml` |

### 4.2 원장·감사 (LED)
| ID | 요구사항 | 출처 | 수단 | 위치 |
|----|--------|-----|-----|-----|
| LED-01 | tasks / task_events / artifacts / review_results / approvals / tokens / publications / cost_ledger / incidents / notes / opportunity_cards / job_runs / settings / audit_log 테이블 | 06 §3, 09 S03 | 코어(SQLite 개발용, PostgreSQL 이식 가능 SQL) | `src/aicompany/db.py` |
| LED-02 | 감사 로그 해시 체인 기록·검증 | 05 Audit, 09 S03 | 코어 | `db.py` |
| LED-03 | agents.yaml → agents 테이블 동기화 | 09 S03 | 코어 | `db.py` |
| LED-04 | 킬 스위치 상태 저장 | 05 §3.2 | 코어 | `db.py`(settings 테이블) |

### 4.3 업무 생애주기·할당 (TSK)
| ID | 요구사항 | 출처 | 수단 | 위치 |
|----|--------|-----|-----|-----|
| TSK-01 | 20개 상태와 허용 전이표, 비허용 전이 거부 | 04 §2 | 코어 | `state_machine.py` |
| TSK-02 | 재시도 ≤3, 수정 루프 ≤2 → ESCALATED | 04 §2 | 코어 | `state_machine.py` |
| TSK-03 | 업무 생성(템플릿·수용기준·RACI·결재등급·예산) | 04 §3.3 | MCP 도구 `task_create` | `tools.py` |
| TSK-04 | 할당 점수 함수 + 하드 제약(역할·예산·휴면·자기검수 금지) | 04 §3.2 | 코어 | `assignment.py` |
| TSK-05 | LLM은 상태를 직접 바꾸지 못하고 "요청"만 | 04 §2, 09 §2.3 | MCP 도구 `task_request_transition`(엔진 검증) | `tools.py` |

### 4.4 결재 (APV)
| ID | 요구사항 | 출처 | 수단 | 위치 |
|----|--------|-----|-----|-----|
| APV-01 | 결재 등급 자동 판정(R0~R4, BLOCK) | 04 §4.3 | 코어 규칙엔진 | `approval.py` |
| APV-02 | R1 자동결재 + 1회용 게시 토큰 발급(만료 15분) | 04 §4.1, 09 S10 | 코어 + 도구 `approval_request` | `approval.py`, `tools.py` |
| APV-03 | R2/R3 결재함 적재, SLA 마감시각 | 04 §4.4 | 코어 | `approval.py` |
| APV-04 | CEO 결재(승인/조건부/반려 사유코드/보류) | 04 §4.6~4.7 | CLI | `cli.py` |
| APV-05 | 무응답 기본 동작(게시 보류 48h 만료, 지출 자동반려 등) | 04 §4.5 | 코어 + CLI `approvals sweep` | `approval.py` |
| APV-06 | 게이트 FAIL 시 상신 불가 | 04 §4.3 | 코어 | `approval.py` |
| APV-07 | 열람 시간 기록(형식적 결재 탐지) | 05 F1 | CLI | `cli.py` |

### 4.5 2선 게이트 (GAT)
| ID | 요구사항 | 출처 | 수단 | 위치 |
|----|--------|-----|-----|-----|
| GAT-01 | 대가성 문구 존재·위치(제목/첫 문단 이전) | 05 A3, 08 §12 | 코어 규칙 | `gates.py` |
| GAT-02 | AI 활용 고지 블록 | 08 §12 | 코어 규칙 | `gates.py` |
| GAT-03 | 금칙어·과장 표현, YMYL 키워드 플래그 | 05 A7 | 코어 규칙 + `knowledge/blocklists` | `gates.py` |
| GAT-04 | 링크 화이트리스트 | 05 D1 | 코어 규칙 | `gates.py` |
| GAT-05 | 이미지 라이선스 메타 100% | 05 A4 | 코어 규칙 | `gates.py` |
| GAT-06 | 자사 아카이브 유사도(임계 0.85) | 05 A1·A2 | 코어(n-gram 유사도; 운영 시 임베딩 교체) | `gates.py` |
| GAT-07 | 출처 개수·구조 규칙 | 09 S09 | 코어 규칙 | `gates.py` |
| GAT-08 | LLM 판정(사실 검증·고유가치·정책) | 09 S09 | 서브에이전트 GOV.QA·ORIGINALITY·COMPLIANCE + 스킬 | `agents/prompts`, `.claude/skills` |
| GAT-09 | 작성 모델 ≠ 검수 모델 | 02 P2 | 서브에이전트 모델 티어 + 도구 검사 | `agents_factory.py`, `tools.py` |

### 4.6 예산·비용 (BUD)
| ID | 요구사항 | 출처 | 수단 | 위치 |
|----|--------|-----|-----|-----|
| BUD-01 | 잡 단위 비용 상한 | 05 C2 | SDK `max_budget_usd` | `runner.py` |
| BUD-02 | 회사 월 예산·잡 예산 잔여 계산, 소진 시 실행 거부 | 05 C2 | 코어 | `budget.py` |
| BUD-03 | 실행 비용 기록(ResultMessage.total_cost_usd) | 05 E3 | 러너 | `runner.py` |
| BUD-04 | 지출성 도구 호출 전 예산 확인 | 04 §4.3 | 훅 | `hooks.py` |

### 4.7 훅 (HOK)
| ID | 요구사항 | 이벤트 | 위치 |
|----|--------|------|-----|
| HOK-01 | 킬 스위치 ON이면 모든 외부 실행(게시·지출·알림) 도구 deny | PreToolUse | `hooks.py` |
| HOK-02 | 게시 도구는 유효한 1회용 결재 토큰 필수 | PreToolUse (`^mcp__company__publish`) | `hooks.py` |
| HOK-03 | 2-Agent 규칙: 외부 입력(WebFetch/WebSearch/댓글 읽기)을 받은 에이전트의 게시·지출 도구 deny | PreToolUse + PostToolUse | `hooks.py` |
| HOK-04 | 역할별 도구 허용목록 재확인(방어 심층화) | PreToolUse | `hooks.py` |
| HOK-05 | 모든 도구 호출 감사 로그(해시 체인) | PostToolUse / PostToolUseFailure | `hooks.py` |
| HOK-06 | 외부 텍스트 결과에 "비신뢰 데이터" 컨텍스트 부착 | PostToolUse (WebFetch 등) | `hooks.py` |
| HOK-07 | 서브에이전트 시작·종료 원장 기록 | SubagentStart / SubagentStop | `hooks.py` |
| HOK-08 | 내장 위험 도구(Bash·Write·Edit) 차단 | PreToolUse | `hooks.py` + `tools=` 가용성 제거 |
| HOK-09 | 훅 내부 오류 시 fail-closed(deny) | 전 PreToolUse | `hooks.py` |
| HOK-10 | 파일 읽기(Read·Glob·Grep)를 허용 디렉터리로 제한(.env·DB 보호) | PreToolUse | `hooks.py`, `runtime.yaml read_allowed_dirs` |
| HOK-11 | 위임 대상은 회사 서브에이전트만(내장 general-purpose·Explore 등 차단), 스킬은 역할 배정분만 호출 | PreToolUse (`Agent`, `Skill`) | `hooks.py` |

### 4.8 커스텀 도구 — `mcp__company__*` (TOL)
| ID | 도구 | 기능 | 권한 등급 |
|----|-----|-----|--------|
| TOL-01 | `task_create` | 업무 생성(완료 정의 필수, 미지정 시 할당 점수로 자동 배정) | write |
| TOL-02 | `task_request_transition` | 상태 전이 요청(엔진 검증, Agent 요청 가능 전이만) | write |
| TOL-03 | `task_get` / `task_list` | 원장 조회 | read |
| TOL-04 | `artifact_save` | 산출물 저장(해시·작성 모델·출처·이미지 라이선스 메타) | write |
| TOL-05 | `gate_run_rules` | 규칙 게이트 실행·결과 기록 | write |
| TOL-06 | `review_record` | LLM 검수 결과 기록(검수 모델 ≠ 작성 모델, 규칙 FAIL 뒤집기 금지) | write |
| TOL-07 | `approval_request` | 결재 등급 판정·상신·R2/R3 CEO 알림 | write |
| TOL-08 | `publish_content` | 엔진 발급 1회용 토큰으로 게시(게시 직전 컴플라이언스 재검사, 개발: 로컬 출력) | publish |
| TOL-09 | `package_export` | 티스토리/네이버용 1클릭 패키지 | write |
| TOL-10 | `opportunity_card_save` | 기회 카드 저장(중복 검사) | write |
| TOL-11 | `notify_ceo` | CEO 알림(개발: outbox 파일) | publish |
| TOL-12 | `report_metrics` | 보고서용 수치(SQL) 조회 | read |
| TOL-13 | `incident_open` | 사고 등록(high/critical → P0 업무 + 긴급 알림) | write |
| TOL-14 | `artifact_get` | 산출물 본문·메타 조회 | read |
| TOL-15 | `opportunity_card_list` | 기회 카드 점수순 조회 | read |
| TOL-16 | `record_note` | 계획·목표·스코어카드·의사결정·지식 기록(write:* 다수 권한 대응) | write |
| TOL-17 | `change_request` | SOP·브랜드 가이드·레지스트리·토큰 회수 변경 요청(결재 업무 생성) | write |
| TOL-18 | `budget_stop` | FinOps 지출 동결 + R4 사고 | write |
| TOL-19 | `media_generate` | 이미지·TTS·영상 생성(지출, 예산 확인·비용 기록) | spend |

### 4.9 서브에이전트 (AGT)
| ID | 요구사항 | 위치 |
|----|--------|-----|
| AGT-01 | agents.yaml → `AgentDefinition` 자동 생성(가동 Phase·상태 필터) | `agents_factory.py` |
| AGT-02 | 공통 프롬프트 골격 + 역할별 프롬프트 파일 | `agents/prompts/_common.md`, `agents/prompts/<ID>.md` |
| AGT-03 | Phase 1 가동 32개 역할 전부 프롬프트 보유 | `agents/prompts/` |
| AGT-04 | 서브에이전트 이름 규칙(소문자·하이픈, 예 `blog-writer`) ↔ agents.yaml ID 상호 변환 | `agents_factory.py` |
| AGT-05 | 역할별 스킬 사전 로드 | `config/runtime.yaml`(role_skills) |

### 4.10 스킬 (SKL)
| ID | 스킬 | 사용 역할 |
|----|-----|--------|
| SKL-01 | `opportunity-card` | Research 계열 |
| SKL-02 | `daily-planning` | PLAN.CONTENT, CEO.COS |
| SKL-03 | `blog-writing` | BLOG.TOPIC·WRITER·OPTIMIZER |
| SKL-04 | `fact-check` | GOV.QA |
| SKL-05 | `originality-check` | GOV.ORIGINALITY |
| SKL-06 | `compliance-check` | GOV.COMPLIANCE |
| SKL-07 | `approval-request` | CEO.COS, CEO.APPROVAL, Lead |
| SKL-08 | `daily-brief` | CEO.BRIEFING |
| SKL-09 | `incident-response` | CEO.COS(사고 모드), GOV.SECURITY |
| SKL-10 | `sop-revision` | KNW.SOP, KNW.MEMORY |

### 4.11 실행·운영 (RUN)
| ID | 요구사항 | 위치 |
|----|--------|-----|
| RUN-01 | 잡 실행기: 잡 정의 → 메인 프롬프트·옵션 구성 → `query()` → 결과·비용 기록 | `runner.py` |
| RUN-02 | 드라이런: API 호출 없이 옵션·에이전트·훅 구성을 출력/검증 | `runner.py`, `cli.py` |
| RUN-03 | CLI: `init`, `sync-agents`, `run-job`, `approvals list/decide/sweep`, `kill-switch`, `report daily`, `audit verify` | `cli.py` |
| RUN-04 | 스케줄러 예시(cron) | 문서 12 §3 |
| RUN-05 | 일일 보고서(SQL 수치 + 템플릿) | `reports.py` |

### 4.12 품질·검증 (QA)
| ID | 요구사항 | 위치 |
|----|--------|-----|
| QA-01 | 코어 단위 테스트(상태머신·결재·게이트·예산·할당·감사) | `tests/` |
| QA-02 | 훅 단위 테스트(실제 훅 콜백에 입력 dict 주입) | `tests/test_hooks.py` |
| QA-03 | 서브에이전트 팩토리 테스트(Phase 1 = 32개, 도구 매핑, 모델 분리) | `tests/test_agents_factory.py` |
| QA-04 | 설정·커버리지 점검 스크립트(누락 탐지) | `scripts/check_coverage.py` |
| QA-05 | CI(GitHub Actions)에서 테스트·점검 실행 | `.github/workflows/ci.yml` |
| QA-06 | 라이브 스모크 테스트(자격 증명 필요, 비용 발생 — 사람 승인 후) | 문서 12 §2 D16 |

---

## 5. 프레임워크로 구현하지 않는 것 (외부 구성요소)

| 항목 | 이유 | 대체 |
|-----|-----|-----|
| 스케줄러 | SDK는 실행 엔진이지 스케줄러가 아님 | cron/systemd timer → `aicompany run-job` |
| 메신저 결재봇 | 사람 인터페이스 | Phase 1은 CLI, 이후 Slack/Telegram 봇이 동일 코어 호출 |
| 플랫폼 실제 API(WordPress, YouTube, 쿠팡) | 자격 증명·계정(위임 불가 업무) 필요 | 도구 내부 어댑터 인터페이스 + 개발용 로컬 어댑터 |
| 임베딩·벡터 DB | 외부 서비스 | 개발용 n-gram 유사도, 운영 시 교체 |
| 세무·계정·계약 | 위임 불가(문서 04 §7) | 사람 |

---

## 6. 프레임워크 제약·주의사항과 대응

| 제약(레퍼런스) | 영향 | 대응 |
|--------------|-----|-----|
| 스킬 `skills` 옵션은 필터일 뿐 샌드박스 아님(R2) | 스킬 파일은 Read로 접근 가능 | 스킬에 비밀 금지, 강제는 훅·도구에서 |
| 서브에이전트는 부모 대화를 받지 않음(R1) | 메인이 필요한 정보를 프롬프트로 넘겨야 함 | 업무 ID(task_id)만 넘기고 서브에이전트가 `task_get`으로 원장에서 읽음 |
| 서브에이전트 기본 백그라운드 실행(R1) | 메인이 결과를 기다리지 않을 수 있음 | 메인 프롬프트에 "결과를 기다린 후 다음 단계" 명시, 원장 상태로 동기화 |
| `on_failure="block"`은 Python SDK 0.2.177+ (R3) | 현재 0.2.172 | 훅 내부 try/except로 fail-closed 직접 구현(HOK-09) |
| Python `@tool`은 `structuredContent` 미전달(R4) | 구조화 결과 불가 | JSON 문자열을 text 블록으로 반환 |
| 여러 PreToolUse 훅 결정 우선순위 deny 우선(R3) | 훅 간 충돌 | 각 훅은 deny 또는 무응답(통과)만 반환, allow는 반환하지 않음 |
| 서브에이전트 깊이·동시성 기본값(R1) | 비용 폭주 | `env`로 깊이 1, 동시성 4 제한 + `max_budget_usd` |
| Agent 도구 이름(`Agent`/구 `Task`)(R1) | 호환 | 감지·허용 시 두 이름 모두 처리 |
| 실행 환경의 내장·사용자 서브에이전트와 스킬이 init에 함께 노출됨(실측: general-purpose, Explore, 환경 스킬) | 회사 밖 에이전트·스킬로 위임될 위험 | HOK-11: Agent의 subagent_type·Skill 이름을 훅에서 허용목록으로 검사 |
| 세션 사이 결재 대기 | 세션을 몇 시간 붙잡을 수 없음 | 결재는 원장에 영속, 다음 잡(`publish`)이 토큰으로 재개(R7) |

---

## 7. 구현 산출물 디렉터리 구조

```
agentCompanyProject/
├─ pyproject.toml
├─ config/
│  ├─ agents.yaml · approval_matrix.yaml · daily_workflow.yaml · task_schema.json   (기존)
│  ├─ tool_permissions.yaml      # CFG-04 추상 권한 → 도구명
│  └─ runtime.yaml               # CFG-05 모델 티어, 현재 Phase, 역할별 스킬, 예산
├─ agents/prompts/
│  ├─ _common.md                 # 공통 골격
│  └─ <AGENT_ID>.md              # 역할별 (Phase 1: 32개)
├─ .claude/skills/<skill>/SKILL.md   # SKL-01~10
├─ knowledge/                    # 브랜드 가이드·컴플라이언스 템플릿·금칙어·링크 화이트리스트
├─ src/aicompany/
│  ├─ config.py · db.py · state_machine.py · approval.py · gates.py
│  ├─ budget.py · assignment.py · reports.py
│  ├─ tools.py                   # in-process MCP 서버 (mcp__company__*)
│  ├─ hooks.py                   # 거버넌스 훅
│  ├─ agents_factory.py          # AgentDefinition 생성
│  ├─ runner.py                  # 잡 실행기 (query)
│  └─ cli.py                     # aicompany CLI
├─ scripts/check_coverage.py     # 누락 점검
├─ tests/
└─ .github/workflows/ci.yml
```
