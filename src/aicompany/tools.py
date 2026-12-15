"""회사 커스텀 도구 — in-process MCP 서버 `company` (문서 11 TOL-01~19, 문서 09 S06).

도구 이름은 SDK에서 mcp__company__<name>. 모든 도구는 결정론적 코어를 호출할 뿐 LLM이 아니다.
- 쓰기 도구는 `actor`(호출 역할 ID)를 받는다. PreToolUse 훅이 actor와 실제 서브에이전트가 같은지 확인한다.
- 오류는 is_error 결과로 돌려주어 Agent가 스스로 수정·재시도하게 한다(예외로 루프를 끊지 않음).

CompanyTools의 메서드는 동기 함수로 단위 테스트가 가능하고, build_server()가 SDK 도구로 감싼다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

from . import approval as ap
from .assignment import assign
from .budget import BudgetExceeded, ensure_can_spend
from .db import Ledger, canonical, sha256
from .gates import run_rule_gates
from .reports import metrics
from .state_machine import create_task, get_task, transition

GATE_REVIEWERS = {"QA": "GOV.QA", "ORIGINALITY": "GOV.ORIGINALITY", "COMPLIANCE": "GOV.COMPLIANCE"}
ORCHESTRATOR_ROLES = {"CEO.COS", "PMO.TASK", "OPS.RELIABILITY"}
EDITOR_ROLES = {"BLOG.OPTIMIZER", "TIS.IMAGE"}                      # 담당자 산출물을 보완 저장하는 역할
MEDIA_ROLES = {"TIS.IMAGE", "YT.THUMB", "YT.VIDEO", "SH.VIDEO"}
CHANGE_KIND_ACTION = {
    "brand_guide_request": "brand_guide_change",
    "agent_registry_request": "agent_activate",
    "sop_change_request": "",
    "git_pr": "",
    "token_revoke_request": "",
}


class ToolError(ValueError):
    pass


def _s(t: str, desc: str, **extra: Any) -> dict[str, Any]:
    return {"type": t, "description": desc, **extra}


ACTOR = _s("string", "호출하는 역할 ID(예: BLOG.WRITER). 반드시 자신의 역할 ID")
TASK_ID = _s("string", "업무 ID (T-YYYYMMDD-NNNN)")

# 도구 정의: name → (설명, JSON 스키마 properties, required, read_only)
TOOL_SPECS: dict[str, tuple[str, dict[str, Any], list[str], bool]] = {
    "task_create": (
        "업무를 원장에 생성한다. 완료 정의(acceptance_criteria) 필수. assignee를 비우면 할당 점수 함수로 자동 배정.",
        {"actor": ACTOR, "type": _s("string", "업무 유형(예: blog.write, research.trend)"),
         "acceptance_criteria": _s("array", "완료 정의 목록", items={"type": "string"}),
         "priority": _s("string", "P0~P4", enum=["P0", "P1", "P2", "P3", "P4"]),
         "assignee": _s("string", "담당 역할 ID(선택)"), "inputs": _s("object", "입력(기회 카드 ID 등)"),
         "goal_link": _s("string", "기여 목표 ID"), "budget_krw": _s("number", "업무 예산(원)"),
         "channel": _s("string", "게시 채널(예: blog_main)"),
         "is_external": _s("boolean", "외부 게시물이면 true"),
         "template_version": _s("string", "업무 템플릿 버전(예: blog.write@v1)"),
         "topic_cluster": _s("string", "주제 클러스터"), "action": _s("string", "결재 판정용 행위 코드"),
         "deadline": _s("string", "ISO 8601 마감")},
        ["actor", "type", "acceptance_criteria"], False),
    "task_request_transition": (
        "업무 상태 전이를 요청한다(엔진이 허용 여부를 판정). 예: ASSIGNED→IN_PROGRESS, IN_PROGRESS→SELF_CHECKED.",
        {"actor": ACTOR, "task_id": TASK_ID, "to_status": _s("string", "목표 상태"),
         "reason": _s("string", "사유")},
        ["actor", "task_id", "to_status"], False),
    "task_get": ("업무 1건과 이벤트·산출물·게이트 결과를 조회한다.", {"task_id": TASK_ID}, ["task_id"], True),
    "task_list": (
        "업무 목록을 조회한다.",
        {"status": _s("string", "상태 필터"), "assignee": _s("string", "담당 필터"),
         "type": _s("string", "유형 접두어 필터"), "limit": _s("integer", "최대 건수(기본 50)")},
        [], True),
    "artifact_save": (
        "업무 산출물(초안)을 저장한다. 담당자만 저장 가능. 이미지에는 license·source 메타 필수.",
        {"actor": ACTOR, "task_id": TASK_ID, "kind": _s("string", "blog|tistory|script|report|other"),
         "title": _s("string", "제목"), "body": _s("string", "본문(Markdown)"),
         "sources": _s("array", "1차 출처 URL", items={"type": "string"}),
         "images": _s("array", "이미지 메타 [{src, license, source}]", items={"type": "object"}),
         "has_affiliate": _s("boolean", "제휴 링크 포함 여부")},
        ["actor", "task_id", "kind", "title", "body"], False),
    "artifact_get": (
        "산출물 본문과 메타를 조회한다(artifact_id 또는 task_id의 최신).",
        {"artifact_id": _s("string", "산출물 ID"), "task_id": TASK_ID}, [], True),
    "gate_run_rules": (
        "산출물에 규칙 게이트(대가성 문구 위치, AI 고지, 금칙어, 링크, 라이선스, 유사도, 출처)를 실행·기록한다.",
        {"actor": ACTOR, "artifact_id": _s("string", "산출물 ID")}, ["actor", "artifact_id"], False),
    "review_record": (
        "검수 결과(QA/ORIGINALITY/COMPLIANCE)를 기록한다. 규칙 게이트 FAIL을 PASS로 뒤집을 수 없다.",
        {"actor": ACTOR, "task_id": TASK_ID, "artifact_id": _s("string", "산출물 ID"),
         "gate": _s("string", "QA|ORIGINALITY|COMPLIANCE", enum=["QA", "ORIGINALITY", "COMPLIANCE"]),
         "result": _s("string", "PASS|FAIL", enum=["PASS", "FAIL"]), "score": _s("number", "0~1"),
         "reasons": _s("array", "근거·수정 요청", items={"type": "string"})},
        ["actor", "task_id", "artifact_id", "gate", "result"], False),
    "approval_request": (
        "결재 등급을 자동 판정해 상신한다. R1=자동결재, R2/R3=결재함+CEO 알림, 게이트 미통과=BLOCK.",
        {"actor": ACTOR, "task_id": TASK_ID, "summary": _s("string", "30초 판단용 요약(요청·근거3줄·리스크)"),
         "cost_krw": _s("number", "요청 비용(원)"), "urgent": _s("boolean", "긴급 여부")},
        ["actor", "task_id", "summary"], False),
    "publish_content": (
        "결재된 업무의 산출물을 게시한다. 엔진이 발급한 1회용 결재 토큰 필수.",
        {"actor": ACTOR, "task_id": TASK_ID, "token": _s("string", "결재 토큰(tok_...)")},
        ["actor", "task_id", "token"], False),
    "package_export": (
        "티스토리·네이버용 1클릭 게시 패키지(본문+체크리스트)를 만든다. 결재된 업무만.",
        {"actor": ACTOR, "task_id": TASK_ID}, ["actor", "task_id"], False),
    "opportunity_card_save": (
        "기회 카드를 저장한다(키워드 기준 중복 제거).",
        {"actor": ACTOR, "title": _s("string", "제목"), "keyword": _s("string", "핵심 키워드"),
         "source": _s("string", "데이터 출처"), "score": _s("number", "기회 점수 0~100"),
         "evidence": _s("object", "근거(검색량, 경쟁도, 수익 모델 등)")},
        ["actor", "title", "keyword", "source", "score"], False),
    "opportunity_card_list": (
        "최근 기회 카드를 점수순으로 조회한다.",
        {"days": _s("integer", "최근 N일(기본 7)"), "limit": _s("integer", "최대 건수(기본 30)")}, [], True),
    "notify_ceo": (
        "CEO에게 알림을 보낸다(개발: var/outbox 파일, 운영: 메신저 봇).",
        {"actor": ACTOR, "subject": _s("string", "제목"), "body": _s("string", "본문"),
         "urgent": _s("boolean", "긴급")}, ["actor", "subject", "body"], False),
    "report_metrics": (
        "보고용 수치를 원장 SQL로 산출한다(LLM은 수치를 만들지 말고 이 결과를 인용).",
        {"days": _s("integer", "집계 기간(일, 기본 1)")}, [], True),
    "incident_open": (
        "사고를 등록한다. critical이면 R4(선조치 후보고) 업무와 CEO 긴급 알림을 만든다.",
        {"actor": ACTOR, "severity": _s("string", "low|medium|high|critical",
                                        enum=["low", "medium", "high", "critical"]),
         "title": _s("string", "제목"), "detail": _s("string", "상세")},
        ["actor", "severity", "title"], False),
    "record_note": (
        "계획·목표·스코어카드·의사결정·지식 등 내부 기록을 남긴다.",
        {"actor": ACTOR, "kind": _s("string", "plan|goals|report|scorecard|decision_log|knowledge_base|..."),
         "content": _s("string", "내용"), "task_id": TASK_ID}, ["actor", "kind", "content"], False),
    "change_request": (
        "SOP·브랜드 가이드·Agent 레지스트리·토큰 회수 등 변경 요청 업무를 만든다(결재 필요).",
        {"actor": ACTOR, "kind": _s("string", "sop_change_request|brand_guide_request|agent_registry_request|"
                                              "token_revoke_request|git_pr"),
         "title": _s("string", "제목"), "detail": _s("string", "변경 내용·근거")},
        ["actor", "kind", "title", "detail"], False),
    "budget_stop": (
        "FinOps 지출 동결(모든 지출 도구 차단) + R4 사고 등록.",
        {"actor": ACTOR, "reason": _s("string", "사유")}, ["actor", "reason"], False),
    "media_generate": (
        "이미지·TTS·영상 생성(지출). 예산 확인 후 생성하고 라이선스 메타를 기록한다(개발: 자리표시 파일).",
        {"actor": ACTOR, "task_id": TASK_ID, "kind": _s("string", "image|tts|video"),
         "prompt": _s("string", "생성 지시")}, ["actor", "task_id", "kind", "prompt"], False),
}


class CompanyTools:
    def __init__(self, cfg: Any, ledger: Ledger, *, run_id: str = ""):
        self.cfg = cfg
        self.ledger = ledger
        self.run_id = run_id
        self.var = cfg.var_dir

    # ── 공통 ────────────────────────────────────────────────
    def _out(self, sub: str) -> Path:
        p = self.var / sub
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _check_actor(self, actor: str) -> dict[str, Any]:
        a = self.cfg.agents_by_id.get(actor)
        if not a:
            raise ToolError(f"알 수 없는 역할: {actor}")
        if self.ledger.agent_status(actor) != "active":
            raise ToolError(f"{actor}: 비활성({self.ledger.agent_status(actor)}) 상태")
        return a

    def _owns(self, actor: str, task: dict[str, Any]) -> bool:
        raci = task.get("raci") or {}
        return actor in {task.get("assignee"), raci.get("R"), raci.get("A")} or actor in ORCHESTRATOR_ROLES

    def _artifact(self, artifact_id: str) -> dict[str, Any]:
        row = self.ledger.one("SELECT * FROM artifacts WHERE artifact_id=?", (artifact_id,))
        if not row:
            raise ToolError(f"산출물 없음: {artifact_id}")
        row["meta"] = json.loads(row["meta_json"] or "{}")
        row["body"] = Path(row["path"]).read_text(encoding="utf-8") if Path(row["path"]).exists() else ""
        return row

    # ── 업무 ────────────────────────────────────────────────
    def task_create(self, actor: str, type: str, acceptance_criteria: list[str], priority: str = "P2",
                    assignee: str = "", inputs: dict | None = None, goal_link: str = "",
                    budget_krw: float = 0, channel: str = "", is_external: bool = False,
                    template_version: str = "", topic_cluster: str = "", action: str = "",
                    deadline: str = "") -> dict[str, Any]:
        self._check_actor(actor)
        if not assignee:
            assignee = assign(self.cfg, type) or ""
            if not assignee:
                raise ToolError(f"'{type}'를 수행할 가동 중인 역할이 없음(Phase {self.cfg.current_phase})")
        elif assignee not in {a["id"] for a in self.cfg.active_agents()}:
            raise ToolError(f"{assignee}: 현재 Phase에서 가동 중인 역할이 아님")
        tid = create_task(self.ledger, type=type, created_by=actor, priority=priority, assignee=assignee,
                          inputs=inputs, acceptance_criteria=acceptance_criteria,
                          raci={"R": assignee, "A": actor}, goal_link=goal_link, budget_krw=budget_krw,
                          channel=channel, is_external=is_external, template_version=template_version,
                          topic_cluster=topic_cluster, action=action, deadline=deadline)
        return {"task_id": tid, "assignee": assignee, "status": get_task(self.ledger, tid)["status"]}

    def task_request_transition(self, actor: str, task_id: str, to_status: str, reason: str = "") -> dict:
        self._check_actor(actor)
        task = get_task(self.ledger, task_id)
        if not self._owns(actor, task):
            raise ToolError(f"{actor}는 {task_id}의 담당(R/A)이 아님")
        final = transition(self.ledger, task_id, to_status, actor, reason, by_agent=True)
        return {"task_id": task_id, "status": final}

    def task_get(self, task_id: str) -> dict[str, Any]:
        t = get_task(self.ledger, task_id)
        for k in ("inputs_json", "acceptance_json", "raci_json"):
            t.pop(k, None)
        t["events"] = self.ledger.query(
            "SELECT from_status, to_status, actor, reason, at FROM task_events WHERE task_id=? ORDER BY id", (task_id,))
        t["artifacts"] = self.ledger.query(
            "SELECT artifact_id, kind, title, author_agent, created_at FROM artifacts WHERE task_id=?", (task_id,))
        t["gates"] = self.ledger.query(
            "SELECT gate, result, score, reasons_json, reviewer_agent, at FROM review_results WHERE task_id=?"
            " ORDER BY id", (task_id,))
        return t

    def task_list(self, status: str = "", assignee: str = "", type: str = "", limit: int = 50) -> dict:
        sql, params = "SELECT task_id, type, priority, status, assignee, channel, updated_at FROM tasks WHERE 1=1", []
        if status:
            sql += " AND status=?"; params.append(status)
        if assignee:
            sql += " AND assignee=?"; params.append(assignee)
        if type:
            sql += " AND type LIKE ?"; params.append(type + "%")
        sql += " ORDER BY priority, updated_at DESC LIMIT ?"
        params.append(int(limit))
        return {"tasks": self.ledger.query(sql, params)}

    # ── 산출물·게이트 ─────────────────────────────────────────
    def artifact_save(self, actor: str, task_id: str, kind: str, title: str, body: str,
                      sources: list[str] | None = None, images: list[dict] | None = None,
                      has_affiliate: bool = False) -> dict[str, Any]:
        self._check_actor(actor)
        task = get_task(self.ledger, task_id)
        if actor != task.get("assignee") and actor not in EDITOR_ROLES:
            raise ToolError(f"{actor}는 {task_id}의 담당자가 아님(산출물은 담당자·편집 역할만 저장)")
        if task["status"] not in ("IN_PROGRESS", "REVISION", "SELF_CHECKED"):
            raise ToolError(f"{task_id}: 상태 {task['status']}에서는 산출물 저장 불가(IN_PROGRESS 필요)")
        aid = self.ledger.next_id("ART", "artifacts", "artifact_id")
        path = self._out("artifacts") / f"{aid}.md"
        path.write_text(f"# {title}\n\n{body}" if not body.lstrip().startswith("#") else body, encoding="utf-8")
        meta = {"sources": sources or [], "images": images or [], "has_affiliate": bool(has_affiliate),
                "title": title}
        self.ledger.execute(
            "INSERT INTO artifacts(artifact_id, task_id, kind, title, path, content_hash, author_agent, author_model,"
            " meta_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (aid, task_id, kind, title, str(path), sha256(path.read_text(encoding="utf-8")), actor,
             self.cfg.model_for(actor), canonical(meta), self.ledger.now_iso()))
        self.ledger.audit(actor, "artifact.save", task_id, {"artifact_id": aid, "kind": kind})
        return {"artifact_id": aid, "path": str(path.relative_to(self.cfg.root)) if path.is_relative_to(self.cfg.root)
                else str(path)}

    def artifact_get(self, artifact_id: str = "", task_id: str = "") -> dict[str, Any]:
        if not artifact_id:
            if not task_id:
                raise ToolError("artifact_id 또는 task_id 필요")
            row = self.ledger.one("SELECT artifact_id FROM artifacts WHERE task_id=? ORDER BY created_at DESC,"
                                  " artifact_id DESC LIMIT 1", (task_id,))
            if not row:
                raise ToolError(f"{task_id}: 산출물 없음")
            artifact_id = row["artifact_id"]
        a = self._artifact(artifact_id)
        return {k: a[k] for k in ("artifact_id", "task_id", "kind", "title", "author_agent", "author_model",
                                  "content_hash", "meta", "body")}

    def _archive(self, exclude_task: str) -> list[tuple[str, str]]:
        rows = self.ledger.query(
            "SELECT a.artifact_id, a.path FROM artifacts a JOIN publications p ON p.task_id=a.task_id"
            " WHERE a.task_id != ?", (exclude_task,))
        out = []
        for r in rows:
            p = Path(r["path"])
            if p.exists():
                out.append((r["artifact_id"], p.read_text(encoding="utf-8")))
        return out

    def _rule_gates(self, art: dict[str, Any]) -> dict[str, Any]:
        meta = art["meta"]
        return run_rule_gates(self.cfg, title=meta.get("title") or art["title"], body=art["body"],
                              has_affiliate=bool(meta.get("has_affiliate")), sources=meta.get("sources"),
                              images=meta.get("images"), archive=self._archive(art["task_id"]),
                              content_type=art["kind"])

    def gate_run_rules(self, actor: str, artifact_id: str) -> dict[str, Any]:
        self._check_actor(actor)
        art = self._artifact(artifact_id)
        results = self._rule_gates(art)
        now = self.ledger.now_iso()
        for g, r in results.items():
            self.ledger.execute(
                "INSERT INTO review_results(task_id, artifact_id, gate, result, score, reasons_json, reviewer_agent,"
                " reviewer_model, at) VALUES (?,?,?,?,?,?,?,?,?)",
                (art["task_id"], artifact_id, g, r.result, r.score, json.dumps(r.reasons, ensure_ascii=False),
                 "rules", "rules", now))
        if results["QA"].flags.get("is_ymyl"):
            self.ledger.execute("UPDATE tasks SET is_ymyl=1 WHERE task_id=?", (art["task_id"],))
        self.ledger.audit(actor, "gate.rules", art["task_id"],
                          {"artifact_id": artifact_id, **{g: r.result for g, r in results.items()}})
        return {"artifact_id": artifact_id, "results": {g: r.as_dict() for g, r in results.items()},
                "all_pass": all(r.result == "PASS" for r in results.values())}

    def review_record(self, actor: str, task_id: str, artifact_id: str, gate: str, result: str,
                      score: float | None = None, reasons: list[str] | None = None) -> dict[str, Any]:
        self._check_actor(actor)
        if GATE_REVIEWERS.get(gate) != actor:
            raise ToolError(f"{gate} 게이트는 {GATE_REVIEWERS.get(gate)}만 기록 가능")
        art = self._artifact(artifact_id)
        if art["task_id"] != task_id:
            raise ToolError("산출물과 업무가 일치하지 않음")
        if art["author_agent"] == actor:
            raise ToolError("자기 검수 금지(작성자 = 검수자)")
        reviewer_model = self.cfg.model_for(actor)
        if reviewer_model == art["author_model"]:
            raise ToolError(f"작성 모델과 검수 모델이 같음({reviewer_model}) — 문서 02 P2")
        rules = self.ledger.query("SELECT result FROM review_results WHERE artifact_id=? AND gate=?"
                                  " AND reviewer_agent='rules'", (artifact_id, gate))
        if not rules:
            raise ToolError("규칙 게이트(gate_run_rules)를 먼저 실행해야 함")
        if result == "PASS" and any(r["result"] == "FAIL" for r in rules):
            raise ToolError("규칙 게이트 FAIL을 PASS로 뒤집을 수 없음 — 작성자에게 수정 요청")
        if result == "FAIL" and not reasons:
            raise ToolError("FAIL에는 근거·수정 요청(reasons)이 필요")
        self.ledger.execute(
            "INSERT INTO review_results(task_id, artifact_id, gate, result, score, reasons_json, reviewer_agent,"
            " reviewer_model, at) VALUES (?,?,?,?,?,?,?,?,?)",
            (task_id, artifact_id, gate, result, score, json.dumps(reasons or [], ensure_ascii=False), actor,
             reviewer_model, self.ledger.now_iso()))
        self.ledger.audit(actor, "review.record", task_id, {"gate": gate, "result": result})
        return {"task_id": task_id, "gate": gate, "result": result, "reviewer_model": reviewer_model}

    # ── 결재·게시 ─────────────────────────────────────────────
    def approval_request(self, actor: str, task_id: str, summary: str, cost_krw: float | None = None,
                         urgent: bool = False) -> dict[str, Any]:
        self._check_actor(actor)
        r = ap.request_approval(self.ledger, self.cfg, task_id, actor, summary, cost_krw=cost_krw, urgent=urgent)
        if r["status"] in ("PENDING", "PENDING_RATIFICATION"):
            self._write_outbox(f"[{r['level']}] 결재 요청 {r['approval_id']}",
                               f"업무: {task_id}\n마감: {r.get('due_at')}\n규칙: {', '.join(r['matched_rules'])}\n\n"
                               f"{summary}\n\n결재: aicompany approvals decide {r['approval_id']} APPROVED|REJECTED|ON_HOLD",
                               urgent=urgent or r["level"] == "R4")
        return r

    def publish_content(self, actor: str, task_id: str, token: str) -> dict[str, Any]:
        self._check_actor(actor)
        task = get_task(self.ledger, task_id)
        if task["status"] != "APPROVED":
            raise ToolError(f"{task_id}: APPROVED 아님({task['status']})")
        art = self.artifact_get(task_id=task_id)
        full = self._artifact(art["artifact_id"])
        # 게시 직전 재검사(pre_publish_checks): 결재 후 산출물 변경·정책 변경 대비
        pre = self._rule_gates(full)
        if pre["COMPLIANCE"].result != "PASS":
            raise ToolError(f"게시 전 컴플라이언스 재검사 FAIL: {pre['COMPLIANCE'].reasons}")
        ap.consume_token(self.ledger, token, task_id)
        transition(self.ledger, task_id, "EXECUTING", actor, "publish")
        channel = task.get("channel") or "blog_main"
        out = self._out(f"published/{channel}") / f"{task_id}.md"
        out.write_text(full["body"], encoding="utf-8")
        self.ledger.execute("INSERT INTO publications(task_id, artifact_id, channel, location, token, published_at)"
                            " VALUES (?,?,?,?,?,?)",
                            (task_id, art["artifact_id"], channel, str(out), token[-6:], self.ledger.now_iso()))
        transition(self.ledger, task_id, "DONE", actor, f"published:{out.name}")
        self.ledger.audit(actor, "publish", task_id, {"channel": channel, "artifact_id": art["artifact_id"]})
        return {"task_id": task_id, "channel": channel, "location": str(out), "status": "DONE"}

    def package_export(self, actor: str, task_id: str) -> dict[str, Any]:
        self._check_actor(actor)
        task = get_task(self.ledger, task_id)
        if task["status"] != "APPROVED":
            raise ToolError(f"{task_id}: APPROVED 아님({task['status']})")
        art = self._artifact(self.artifact_get(task_id=task_id)["artifact_id"])
        d = self._out(f"packages/{task_id}")
        (d / "post.md").write_text(art["body"], encoding="utf-8")
        checklist = ["[ ] 제목·본문 붙여넣기", "[ ] 대가성 문구가 첫 문단 이전인지 확인",
                     "[ ] 이미지 업로드(라이선스 메타 확인)", "[ ] AI 활용 고지 확인",
                     f"[ ] 게시 후 URL 기록: aicompany tasks done {task_id} --url <URL>"]
        (d / "CHECKLIST.txt").write_text("\n".join(checklist) + "\n", encoding="utf-8")
        self.ledger.audit(actor, "package.export", task_id, {"dir": str(d)})
        return {"task_id": task_id, "package_dir": str(d)}

    # ── 리서치 ───────────────────────────────────────────────
    def opportunity_card_save(self, actor: str, title: str, keyword: str, source: str, score: float,
                              evidence: dict | None = None) -> dict[str, Any]:
        self._check_actor(actor)
        fp = re.sub(r"\s+", "", keyword.lower())
        if self.ledger.one("SELECT card_id FROM opportunity_cards WHERE fingerprint=?", (fp,)):
            return {"saved": False, "reason": "중복 키워드(아카이브 dedupe)"}
        cid = self.ledger.next_id("OC", "opportunity_cards", "card_id")
        self.ledger.execute(
            "INSERT INTO opportunity_cards(card_id, title, keyword, source, score, fingerprint, data_json, created_by,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (cid, title, keyword, source, float(score), fp, canonical(evidence or {}), actor, self.ledger.now_iso()))
        self.ledger.audit(actor, "opportunity_card.save", cid, {"keyword": keyword, "score": score})
        return {"saved": True, "card_id": cid}

    def opportunity_card_list(self, days: int = 7, limit: int = 30) -> dict[str, Any]:
        from datetime import timedelta
        from .db import iso
        since = iso(self.ledger.now() - timedelta(days=int(days)))
        rows = self.ledger.query("SELECT card_id, title, keyword, source, score, data_json FROM opportunity_cards"
                                 " WHERE created_at>=? ORDER BY score DESC LIMIT ?", (since, int(limit)))
        return {"cards": rows}

    # ── 보고·알림·사고 ─────────────────────────────────────────
    def _write_outbox(self, subject: str, body: str, urgent: bool = False) -> str:
        ts = self.ledger.now().strftime("%Y%m%dT%H%M%S")
        n = len(list(self._out("outbox").glob(f"{ts}*")))
        p = self._out("outbox") / f"{ts}-{n:02d}{'-URGENT' if urgent else ''}.md"
        p.write_text(f"# {subject}\n\n{body}\n", encoding="utf-8")
        return str(p)

    def notify_ceo(self, actor: str, subject: str, body: str, urgent: bool = False) -> dict[str, Any]:
        self._check_actor(actor)
        path = self._write_outbox(subject, f"(발신: {actor})\n\n{body}", urgent)
        self.ledger.audit(actor, "notify.ceo", "", {"subject": subject, "urgent": urgent})
        return {"sent": True, "path": path}

    def report_metrics(self, days: int = 1) -> dict[str, Any]:
        return metrics(self.ledger, self.cfg, days=int(days))

    def incident_open(self, actor: str, severity: str, title: str, detail: str = "") -> dict[str, Any]:
        self._check_actor(actor)
        iid = self.ledger.next_id("INC", "incidents", "incident_id")
        self.ledger.execute("INSERT INTO incidents(incident_id, severity, title, detail, status, opened_by, opened_at)"
                            " VALUES (?,?,?,?,?,?,?)",
                            (iid, severity, title, detail, "OPEN", actor, self.ledger.now_iso()))
        self.ledger.audit(actor, "incident.open", iid, {"severity": severity, "title": title})
        out: dict[str, Any] = {"incident_id": iid}
        if severity in ("high", "critical"):
            tid = create_task(self.ledger, type="incident.response", created_by=actor, priority="P0", source="event",
                              assignee="CEO.COS", inputs={"incident_id": iid},
                              acceptance_criteria=["원인 파악", "선조치 또는 결재 요청", "재발 방지 SOP"])
            out["task_id"] = tid
            out["notify"] = self._write_outbox(f"[{severity.upper()}] 사고 {iid}: {title}", detail, urgent=True)
        return out

    def record_note(self, actor: str, kind: str, content: str, task_id: str = "") -> dict[str, Any]:
        self._check_actor(actor)
        cur = self.ledger.execute("INSERT INTO notes(at, kind, content, task_id, agent_id) VALUES (?,?,?,?,?)",
                                  (self.ledger.now_iso(), kind, content, task_id, actor))
        self.ledger.audit(actor, "note." + kind, task_id, {"note_id": cur.lastrowid})
        return {"note_id": cur.lastrowid}

    def change_request(self, actor: str, kind: str, title: str, detail: str) -> dict[str, Any]:
        self._check_actor(actor)
        if kind not in CHANGE_KIND_ACTION:
            raise ToolError(f"kind 무효: {sorted(CHANGE_KIND_ACTION)}")
        if kind == "token_revoke_request":
            return self.incident_open(actor, "high", f"토큰 회수 요청: {title}", detail)
        tid = create_task(self.ledger, type=f"change.{kind}", created_by=actor, priority="P4", source="improvement",
                          assignee="CEO.COS", action=CHANGE_KIND_ACTION[kind],
                          template_version="" if CHANGE_KIND_ACTION[kind] else "change@v0",
                          inputs={"title": title, "detail": detail},
                          acceptance_criteria=["변경안 검토", "결재 후 반영"])
        return {"task_id": tid}

    def budget_stop(self, actor: str, reason: str) -> dict[str, Any]:
        self._check_actor(actor)
        self.ledger.set_setting("spend_frozen", "on", actor)
        inc = self.incident_open(actor, "critical", "FinOps 지출 동결", reason)
        return {"spend_frozen": True, **inc}

    def media_generate(self, actor: str, task_id: str, kind: str, prompt: str) -> dict[str, Any]:
        self._check_actor(actor)
        task = get_task(self.ledger, task_id)
        if actor != task.get("assignee") and actor not in MEDIA_ROLES:
            raise ToolError(f"{actor}는 {task_id}의 담당이 아님")
        cost = float(self.cfg.runtime["budget"]["per_tool_spend_krw"].get("media_generate", 300))
        try:
            ensure_can_spend(self.ledger, self.cfg, cost)
        except BudgetExceeded as e:
            raise ToolError(str(e)) from e
        ext = {"image": "png.txt", "tts": "mp3.txt", "video": "mp4.txt"}.get(kind, "txt")
        n = len(list(self._out("media").glob(f"{task_id}-*")))
        p = self._out("media") / f"{task_id}-{n:02d}.{ext}"
        p.write_text(f"[개발용 자리표시] {kind}: {prompt}\n", encoding="utf-8")
        self.ledger.record_cost(amount_krw=cost, kind=f"media.{kind}", agent_id=actor, task_id=task_id,
                                job_run_id=self.run_id)
        return {"path": str(p), "license": "generated-own", "source": f"media_generate:{kind}", "cost_krw": cost}

    # ── 디스패치 ─────────────────────────────────────────────
    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name not in TOOL_SPECS:
            raise ToolError(f"알 수 없는 도구: {name}")
        fn: Callable[..., dict[str, Any]] = getattr(self, name)
        return fn(**args)


def _result(payload: Any, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, default=str, indent=1)
    out: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        out["is_error"] = True
    return out


def make_handler(tools: CompanyTools, name: str):
    async def handler(args: dict[str, Any]) -> dict[str, Any]:
        try:
            return _result(tools.call(name, dict(args or {})))
        except (ToolError, ValueError, KeyError, ap.ApprovalError) as e:
            tools.ledger.audit(str((args or {}).get("actor", "?")), "tool.error", name, {"error": str(e)})
            return _result(f"오류: {e}", is_error=True)
    return handler


def build_server(tools: CompanyTools):
    """claude_agent_sdk의 in-process MCP 서버 구성 반환."""
    from claude_agent_sdk import create_sdk_mcp_server, tool
    from mcp.types import ToolAnnotations

    sdk_tools = []
    for name, (desc, props, required, read_only) in TOOL_SPECS.items():
        schema = {"type": "object", "properties": props, "required": required}
        deco = tool(name, desc, schema, annotations=ToolAnnotations(readOnlyHint=read_only))
        sdk_tools.append(deco(make_handler(tools, name)))
    return create_sdk_mcp_server(name=tools.cfg.mcp_server_name, version="1.0.0", tools=sdk_tools)
