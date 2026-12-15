"""서브에이전트 팩토리 테스트 (QA-03, AGT-01~05, GAT-09)"""
from aicompany.agents_factory import (ORCHESTRATOR_ID, allowed_tools_by_agent_type, build_agent_definitions,
                                      build_role_specs, orchestrator_tools, subagent_name)


def test_phase1_subagents(cfg):
    specs = build_role_specs(cfg)
    assert len(specs) == 31 and ORCHESTRATOR_ID not in specs      # 32 - 오케스트레이터(메인 세션)
    defs = build_agent_definitions(cfg)
    assert set(defs) == {subagent_name(i) for i in specs}
    w = defs["blog-writer"]
    assert w.model == "sonnet" and "blog-writing" in w.skills
    assert "mcp__company__artifact_save" in w.tools and "WebSearch" in w.tools


def test_two_agent_rule_and_forbidden(cfg):
    outward = {cfg.mcp_name(t) for t in cfg.tool_class("publish") + cfg.tool_class("spend")}
    for s in build_role_specs(cfg, 3).values():
        assert not {"Bash", "Write", "Edit"} & set(s.tools)
        assert "Bash" in s.disallowed and "Agent(fork)" in s.disallowed
        if s.untrusted:
            assert not outward & set(s.tools), s.agent_id
            assert outward <= set(s.disallowed)


def test_publisher_has_publish_tool_no_web(cfg):
    s = build_role_specs(cfg)["BLOG.PUBLISHER"]
    assert "mcp__company__publish_content" in s.tools and not s.untrusted


def test_prompts_exist_for_phase1(cfg):
    for s in build_role_specs(cfg).values():
        assert "역할 전용 프롬프트가 아직 없다" not in s.prompt, s.agent_id
        assert s.agent_id in s.prompt


def test_orchestrator_tools(cfg):
    t = orchestrator_tools(cfg)
    assert "Agent" in t and "mcp__company__approval_request" in t and "WebFetch" not in t
    assert "" in allowed_tools_by_agent_type(cfg)
