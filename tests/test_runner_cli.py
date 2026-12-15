"""러너·CLI 테스트 (RUN-01~03·05, 드라이런 RUN-02)"""
import json

import pytest

from aicompany import cli
from aicompany.runner import plan_job, run_job


def test_dry_run_all_jobs(cfg, ledger):
    for job_id in cfg.jobs:
        res = run_job(cfg, ledger, job_id, dry_run=True, force=True)
        assert res["status"] in ("DRY_RUN", "SKIPPED"), (job_id, res)
        if res["status"] == "DRY_RUN":
            o = res["options"]
            assert o["permission_mode"] == "dontAsk" and o["max_budget_usd"] > 0
            assert "company" in o["mcp_servers"] and "PreToolUse" in o["hook_events"]
            assert o["env"]["CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH"] == "1"
            for name, sub in o["subagents"].items():
                assert all(t not in ("Bash", "Write", "Edit") for t in sub["tools"])


def test_youtube_phase3_skipped(cfg, ledger):
    assert run_job(cfg, ledger, "youtube_weekly_cycle", dry_run=True)["status"] == "SKIPPED"


def test_dependency_and_kill_switch(cfg, ledger):
    assert "선행 잡" in plan_job(cfg, ledger, "planning").skipped
    ledger.set_kill_switch(True, "CEO")
    assert "킬 스위치" in plan_job(cfg, ledger, "publish", force=True).skipped


def test_budget_exhausted(cfg, ledger):
    ledger.record_cost(amount_krw=15000, kind="llm")
    assert "예산" in plan_job(cfg, ledger, "research").skipped


def test_production_prompt_lists_reviewers(cfg, ledger):
    p = plan_job(cfg, ledger, "production", force=True)
    assert {"GOV.QA", "GOV.COMPLIANCE", "BLOG.WRITER"} <= set(p.agent_ids)
    assert "gov-qa" in p.prompt


@pytest.fixture
def home(tmp_path, monkeypatch, cfg):
    import shutil
    for d in ("config", "agents", "knowledge", ".claude"):
        shutil.copytree(cfg.root / d, tmp_path / d)
    monkeypatch.setenv("AICOMPANY_HOME", str(tmp_path))
    return tmp_path


def test_cli_flow(home, capsys):
    assert cli.main(["init"]) == 0
    assert cli.main(["run-job", "research", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "DRY_RUN" in out
    assert cli.main(["kill-switch", "on", "--reason", "test"]) == 0
    assert cli.main(["--actor", "CEO.COS", "kill-switch", "off"]) == 1
    assert cli.main(["kill-switch", "off"]) == 0
    assert cli.main(["approvals", "list"]) == 0
    assert cli.main(["report", "daily"]) == 0
    assert cli.main(["audit", "verify"]) == 0
    capsys.readouterr()
    assert cli.main(["agents"]) == 0
    agents = json.loads(capsys.readouterr().out)
    assert len(agents) == 32
