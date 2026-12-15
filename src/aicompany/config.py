"""설정 로더·검증 (문서 11 CFG-01~05).

config/ 디렉터리의 YAML을 읽어 하나의 Config 객체로 제공한다.
검증 실패는 ConfigError로 즉시 알린다 — 잘못된 설정으로 Agent가 가동되는 일을 막는다.
"""
from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import yaml

VALID_PHASES = {1, 2, 3}
VALID_TIERS = {"S", "M", "L"}
VALID_LEVELS = {"R0", "R1", "R2", "R3", "R4"}


class ConfigError(ValueError):
    pass


def project_root() -> Path:
    """AICOMPANY_HOME 환경변수 또는 이 파일 기준 저장소 루트."""
    env = os.environ.get("AICOMPANY_HOME")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[2]


def _load_yaml(path: Path) -> Any:
    if not path.exists():
        raise ConfigError(f"설정 파일 없음: {path}")
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class Config:
    root: Path
    agents: list[dict[str, Any]]
    approval_matrix: dict[str, Any]
    workflow: dict[str, Any]
    tool_permissions: dict[str, Any]
    runtime: dict[str, Any]
    overrides: dict[str, Any] = field(default_factory=dict)

    # ── 생성 ────────────────────────────────────────────────
    @classmethod
    def load(cls, root: Path | str | None = None, **runtime_overrides: Any) -> "Config":
        root = Path(root).resolve() if root else project_root()
        cdir = root / "config"
        agents_doc = _load_yaml(cdir / "agents.yaml")
        runtime = _load_yaml(cdir / "runtime.yaml")
        runtime.update(runtime_overrides)
        cfg = cls(
            root=root,
            agents=agents_doc["agents"],
            approval_matrix=_load_yaml(cdir / "approval_matrix.yaml"),
            workflow=_load_yaml(cdir / "daily_workflow.yaml"),
            tool_permissions=_load_yaml(cdir / "tool_permissions.yaml"),
            runtime=runtime,
        )
        cfg.validate()
        return cfg

    # ── 조회 ────────────────────────────────────────────────
    @cached_property
    def agents_by_id(self) -> dict[str, dict[str, Any]]:
        return {a["id"]: a for a in self.agents}

    def agent(self, agent_id: str) -> dict[str, Any]:
        try:
            return self.agents_by_id[agent_id]
        except KeyError as e:
            raise ConfigError(f"알 수 없는 Agent: {agent_id}") from e

    @property
    def current_phase(self) -> int:
        return int(self.runtime.get("current_phase", 1))

    def active_agents(self, phase: int | None = None) -> list[dict[str, Any]]:
        """가동 Phase 이하이고 dormant/suspended가 아닌 역할."""
        phase = self.current_phase if phase is None else phase
        return [
            a for a in self.agents
            if a["phase"] <= phase and a.get("status", "active") == "active"
        ]

    @property
    def jobs(self) -> dict[str, dict[str, Any]]:
        return {j["id"]: j for j in self.workflow.get("jobs", [])}

    def job(self, job_id: str) -> dict[str, Any]:
        try:
            return self.jobs[job_id]
        except KeyError as e:
            raise ConfigError(f"알 수 없는 잡: {job_id} (가능: {', '.join(self.jobs)})") from e

    def model_for(self, agent_id: str) -> str:
        models = self.runtime["models"]
        if agent_id in models.get("overrides", {}):
            return models["overrides"][agent_id]
        return models["tier_alias"][self.agent(agent_id)["tier"]]

    def skills_for(self, agent_id: str) -> list[str]:
        out: list[str] = []
        for pattern, skills in (self.runtime.get("role_skills") or {}).items():
            if fnmatch.fnmatchcase(agent_id, pattern):
                for s in skills:
                    if s not in out:
                        out.append(s)
        return out

    # 도구 분류
    def tool_class(self, name: str) -> list[str]:
        return list(self.tool_permissions["classes"].get(name, []))

    @property
    def mcp_server_name(self) -> str:
        return self.tool_permissions.get("mcp_server", "company")

    def mcp_name(self, tool: str) -> str:
        return f"mcp__{self.mcp_server_name}__{tool}"

    def resolve_tools(self, agent_id: str) -> dict[str, list[str]]:
        """추상 권한 → {'company': [...], 'builtin': [...]} (공통 도구 포함, 중복 제거·정렬)."""
        tp = self.tool_permissions
        company = set(tp["common"].get("company", []))
        builtin = set(tp["common"].get("builtin", []))
        for perm in self.agent(agent_id)["tools"]:
            m = tp["permissions"].get(perm)
            if m is None:
                raise ConfigError(f"{agent_id}: 매핑되지 않은 권한 {perm}")
            company |= set(m.get("company", []))
            builtin |= set(m.get("builtin", []))
        return {"company": sorted(company), "builtin": sorted(builtin)}

    @property
    def var_dir(self) -> Path:
        p = Path(self.runtime.get("var_dir", "var"))
        return p if p.is_absolute() else self.root / p

    @property
    def db_path(self) -> Path:
        p = Path(self.runtime.get("db_path", "var/company.db"))
        return p if p.is_absolute() else self.root / p

    def knowledge_lines(self, key: str) -> list[str]:
        """runtime.gates.<key> 가 가리키는 지식 파일의 비어있지 않은 줄(#주석 제외)."""
        rel = self.runtime["gates"].get(key)
        if not rel:
            return []
        path = self.root / rel
        if not path.exists():
            return []
        return [
            ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]

    # ── 검증 ────────────────────────────────────────────────
    def validate(self) -> None:
        errors: list[str] = []
        ids = [a.get("id") for a in self.agents]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            errors.append(f"중복 Agent ID: {sorted(dup)}")
        idset = set(ids)
        perms = self.tool_permissions.get("permissions", {})
        for a in self.agents:
            aid = a.get("id")
            for key in ("id", "name", "team", "reports_to", "phase", "tier", "approval", "tools"):
                if key not in a:
                    errors.append(f"{aid}: 필드 누락 {key}")
            if a.get("reports_to") not in idset | {"CEO"}:
                errors.append(f"{aid}: reports_to 무효 {a.get('reports_to')}")
            if a.get("phase") not in VALID_PHASES:
                errors.append(f"{aid}: phase 무효 {a.get('phase')}")
            if a.get("tier") not in VALID_TIERS:
                errors.append(f"{aid}: tier 무효 {a.get('tier')}")
            if a.get("approval") not in VALID_LEVELS:
                errors.append(f"{aid}: approval 무효 {a.get('approval')}")
            for p in a.get("tools", []):
                if p not in perms:
                    errors.append(f"{aid}: 매핑되지 않은 권한 {p}")
        tiers = set(self.runtime.get("models", {}).get("tier_alias", {}))
        if tiers != VALID_TIERS:
            errors.append(f"runtime.models.tier_alias 티어 불일치: {sorted(tiers)}")
        for oid in self.runtime.get("models", {}).get("overrides", {}):
            if oid not in idset:
                errors.append(f"runtime.models.overrides 알 수 없는 Agent {oid}")
        for job in self.workflow.get("jobs", []):
            refs = list(job.get("agents", [])) + ([job["agent"]] if "agent" in job else [])
            for r in refs:
                if r not in idset:
                    errors.append(f"잡 {job['id']}: 알 수 없는 Agent {r}")
        for rule in self.approval_matrix.get("rules", []):
            if rule.get("then") not in VALID_LEVELS | {"BLOCK"}:
                errors.append(f"결재 규칙 {rule.get('id')}: then 무효")
        forbidden = set(self.tool_class("forbidden_builtin"))
        for perm, m in perms.items():
            bad = forbidden & set(m.get("builtin", []))
            if bad:
                errors.append(f"권한 {perm}: 금지 내장 도구 {sorted(bad)}")
        if errors:
            raise ConfigError("설정 검증 실패:\n- " + "\n- ".join(errors))
