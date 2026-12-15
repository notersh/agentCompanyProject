"""AI FIRST AGENCY Level 0 — Claude Agent SDK 기반 Agent 회사 운영 런타임.

계층(문서 12 §1):
- 코어(결정론): config, db, state_machine, approval, gates, budget, assignment, reports
- SDK 계층: tools(in-process MCP), hooks(거버넌스), agents_factory(서브에이전트), runner(query)
- 인터페이스: cli (CEO 결재·킬 스위치·보고)
"""

__version__ = "0.1.0"
