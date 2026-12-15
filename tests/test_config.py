"""설정 테스트 (CFG-01~05)"""
import pytest

from aicompany.config import Config, ConfigError


def test_load_and_counts(cfg):
    assert len(cfg.agents) == 76
    phases = {p: sum(1 for a in cfg.agents if a["phase"] == p) for p in (1, 2, 3)}
    assert phases == {1: 32, 2: 28, 3: 16}
    assert len(cfg.active_agents(1)) == 32
    assert len(cfg.active_agents(3)) == 76


def test_every_permission_resolves(cfg):
    for a in cfg.agents:
        tools = cfg.resolve_tools(a["id"])
        assert "task_get" in tools["company"]
        assert "Skill" in tools["builtin"]
        assert not set(tools["builtin"]) & set(cfg.tool_class("forbidden_builtin"))


def test_model_mapping_and_reviewer_separation(cfg):
    assert cfg.model_for("GOV.QA") == "opus"
    assert cfg.model_for("BLOG.WRITER") == "sonnet"
    writers = {cfg.model_for(w) for w in cfg.runtime["models"]["writer_roles"]}
    for r in cfg.runtime["models"]["reviewer_roles"]:
        assert cfg.model_for(r) not in writers, r


def test_skill_patterns(cfg):
    assert "opportunity-card" in cfg.skills_for("RES.KW.VOLUME")
    assert cfg.skills_for("BLOG.WRITER") == ["blog-writing"]
    assert cfg.skills_for("PMO.KPI") == []


def test_validation_catches_bad_reports_to(cfg, tmp_path):
    import shutil
    import yaml
    shutil.copytree(cfg.root / "config", tmp_path / "config")
    p = tmp_path / "config" / "agents.yaml"
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    doc["agents"][0]["reports_to"] = "NOPE"
    doc["agents"][1]["tools"].append("publish:unknown")
    p.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ConfigError) as e:
        Config.load(tmp_path)
    assert "reports_to" in str(e.value) and "publish:unknown" in str(e.value)
