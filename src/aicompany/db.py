"""업무 원장(Ledger) DB와 감사 해시 체인 (문서 11 LED-01~04, 문서 09 S03).

- 개발·단일 서버: SQLite. SQL은 표준 위주로 작성해 PostgreSQL 이식이 쉽다.
- 모든 상태 변화는 audit_log에 해시 체인으로 남긴다: hash = sha256(prev_hash + payload_hash).
  한 줄이라도 바뀌면 verify_audit_chain()이 처음 깨진 위치를 돌려준다.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
  id TEXT PRIMARY KEY, name TEXT, team TEXT, reports_to TEXT, origin TEXT,
  phase INTEGER, tier TEXT, model TEXT, default_approval TEXT,
  status TEXT NOT NULL DEFAULT 'active', synced_at TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
  task_id TEXT PRIMARY KEY, type TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'P2',
  status TEXT NOT NULL, source TEXT, goal_link TEXT, assignee TEXT,
  inputs_json TEXT, acceptance_json TEXT, raci_json TEXT,
  approval_level TEXT, budget_krw REAL DEFAULT 0, cost_krw REAL DEFAULT 0,
  retries INTEGER DEFAULT 0, revision_loops INTEGER DEFAULT 0, resubmissions INTEGER DEFAULT 0,
  deadline TEXT, channel TEXT, action TEXT, template_version TEXT, topic_cluster TEXT,
  is_external INTEGER DEFAULT 0, is_ymyl INTEGER DEFAULT 0,
  created_by TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS task_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, from_status TEXT, to_status TEXT,
  actor TEXT, reason TEXT, at TEXT
);
CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT PRIMARY KEY, task_id TEXT, kind TEXT, title TEXT, path TEXT,
  content_hash TEXT, author_agent TEXT, author_model TEXT, meta_json TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS review_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, artifact_id TEXT, gate TEXT,
  result TEXT, score REAL, reasons_json TEXT, reviewer_agent TEXT, reviewer_model TEXT, at TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
  approval_id TEXT PRIMARY KEY, task_id TEXT, level TEXT, status TEXT, kind TEXT,
  matched_rules_json TEXT, summary TEXT, requested_by TEXT, requested_at TEXT, due_at TEXT,
  urgent INTEGER DEFAULT 0, viewed_at TEXT, decided_at TEXT, approver TEXT,
  reason_code TEXT, comment TEXT, view_seconds REAL
);
CREATE TABLE IF NOT EXISTS tokens (
  token TEXT PRIMARY KEY, task_id TEXT, approval_id TEXT, scope TEXT,
  issued_at TEXT, expires_at TEXT, used_at TEXT
);
CREATE TABLE IF NOT EXISTS publications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT, artifact_id TEXT, channel TEXT,
  location TEXT, token TEXT, published_at TEXT
);
CREATE TABLE IF NOT EXISTS cost_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, job_run_id TEXT, task_id TEXT,
  agent_id TEXT, kind TEXT, amount_krw REAL, amount_usd REAL, note TEXT
);
CREATE TABLE IF NOT EXISTS incidents (
  incident_id TEXT PRIMARY KEY, severity TEXT, title TEXT, detail TEXT, status TEXT,
  opened_by TEXT, opened_at TEXT, closed_at TEXT
);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, kind TEXT, content TEXT,
  task_id TEXT, agent_id TEXT
);
CREATE TABLE IF NOT EXISTS opportunity_cards (
  card_id TEXT PRIMARY KEY, title TEXT, keyword TEXT, source TEXT, score REAL,
  fingerprint TEXT UNIQUE, data_json TEXT, created_by TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS job_runs (
  run_id TEXT PRIMARY KEY, job_id TEXT, started_at TEXT, finished_at TEXT, status TEXT,
  cost_usd REAL, cost_krw REAL, session_id TEXT, num_turns INTEGER, error TEXT, dry_run INTEGER
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT, action TEXT, target TEXT,
  payload_json TEXT, payload_hash TEXT, prev_hash TEXT, hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status);
CREATE INDEX IF NOT EXISTS idx_cost_at ON cost_ledger(at);
"""

GENESIS = "0" * 64


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


class Ledger:
    """SQLite 원장. clock을 주입하면 테스트에서 시간을 제어할 수 있다."""

    def __init__(self, path: Path | str, clock: Callable[[], datetime] = utcnow):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.clock = clock
        self._lock = threading.RLock()
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ── 기본 ────────────────────────────────────────────────
    def now(self) -> datetime:
        return self.clock()

    def now_iso(self) -> str:
        return iso(self.now())

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self.conn.execute(sql, tuple(params))
            self.conn.commit()
            return cur

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def next_id(self, prefix: str, table: str, column: str) -> str:
        """예: T-20261215-0001. 날짜별 일련번호."""
        day = self.now().strftime("%Y%m%d")
        head = f"{prefix}-{day}-"
        row = self.one(
            f"SELECT {column} AS v FROM {table} WHERE {column} LIKE ? ORDER BY {column} DESC LIMIT 1",
            (head + "%",),
        )
        n = int(row["v"].rsplit("-", 1)[1]) + 1 if row else 1
        return f"{head}{n:04d}"

    # ── 감사 로그 (해시 체인) ──────────────────────────────────
    def audit(self, actor: str, action: str, target: str = "", payload: Any = None) -> str:
        with self._lock:
            last = self.conn.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
            prev = last["hash"] if last else GENESIS
            at = self.now_iso()
            payload_json = canonical(payload if payload is not None else {})
            payload_hash = sha256(canonical([at, actor, action, target, payload_json]))
            h = sha256(prev + payload_hash)
            self.conn.execute(
                "INSERT INTO audit_log(at, actor, action, target, payload_json, payload_hash, prev_hash, hash)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (at, actor, action, target, payload_json, payload_hash, prev, h),
            )
            self.conn.commit()
            return h

    def verify_audit_chain(self) -> int | None:
        """무결하면 None, 깨졌으면 처음 깨진 audit_log.id."""
        prev = GENESIS
        for r in self.query("SELECT * FROM audit_log ORDER BY id"):
            expect_payload = sha256(canonical([r["at"], r["actor"], r["action"], r["target"], r["payload_json"]]))
            if r["prev_hash"] != prev or r["payload_hash"] != expect_payload or r["hash"] != sha256(prev + expect_payload):
                return r["id"]
            prev = r["hash"]
        return None

    # ── 설정·킬 스위치 ─────────────────────────────────────────
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str, actor: str = "system") -> None:
        self.execute(
            "INSERT INTO settings(key, value, updated_at) VALUES (?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, value, self.now_iso()),
        )
        self.audit(actor, "setting.set", key, {"value": value})

    def kill_switch_on(self) -> bool:
        return self.get_setting("kill_switch", "off") == "on"

    def set_kill_switch(self, on: bool, actor: str, reason: str = "") -> None:
        self.set_setting("kill_switch", "on" if on else "off", actor)
        if on:
            # 문서 05 §3.2: 모든 게시·지출 권한 회수 = 미사용 토큰 무효화
            self.execute("UPDATE tokens SET used_at=? WHERE used_at IS NULL", ("revoked:" + self.now_iso(),))
        self.audit(actor, "kill_switch." + ("on" if on else "off"), "", {"reason": reason})

    def spend_frozen(self) -> bool:
        return self.get_setting("spend_frozen", "off") == "on"

    # ── Agent 레지스트리 동기화 ────────────────────────────────
    def sync_agents(self, cfg: Any) -> int:
        now = self.now_iso()
        n = 0
        for a in cfg.agents:
            self.conn.execute(
                "INSERT INTO agents(id,name,team,reports_to,origin,phase,tier,model,default_approval,status,synced_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, team=excluded.team,"
                " reports_to=excluded.reports_to, origin=excluded.origin, phase=excluded.phase, tier=excluded.tier,"
                " model=excluded.model, default_approval=excluded.default_approval, synced_at=excluded.synced_at",
                (a["id"], a["name"], a["team"], a["reports_to"], a.get("origin"), a["phase"], a["tier"],
                 cfg.model_for(a["id"]), a["approval"], a.get("status", "active"), now),
            )
            n += 1
        self.conn.commit()
        self.audit("system", "agents.sync", "", {"count": n})
        return n

    def agent_status(self, agent_id: str) -> str:
        row = self.one("SELECT status FROM agents WHERE id=?", (agent_id,))
        return row["status"] if row else "active"

    # ── 비용 ────────────────────────────────────────────────
    def record_cost(self, *, amount_krw: float, kind: str, agent_id: str = "", task_id: str = "",
                    job_run_id: str = "", amount_usd: float = 0.0, note: str = "") -> None:
        self.execute(
            "INSERT INTO cost_ledger(at, job_run_id, task_id, agent_id, kind, amount_krw, amount_usd, note)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (self.now_iso(), job_run_id, task_id, agent_id, kind, amount_krw, amount_usd, note),
        )
        if task_id:
            self.execute("UPDATE tasks SET cost_krw = cost_krw + ? WHERE task_id=?", (amount_krw, task_id))
        self.audit(agent_id or "system", "cost.record", task_id,
                   {"kind": kind, "krw": amount_krw, "usd": amount_usd})

    def spent_krw_since(self, since: datetime) -> float:
        row = self.one("SELECT COALESCE(SUM(amount_krw),0) AS s FROM cost_ledger WHERE at >= ?", (iso(since),))
        return float(row["s"]) if row else 0.0

    def add_hours(self, hours: float) -> str:
        return iso(self.now() + timedelta(hours=hours))


def open_ledger(cfg: Any, clock: Callable[[], datetime] = utcnow) -> Ledger:
    return Ledger(cfg.db_path, clock=clock)
