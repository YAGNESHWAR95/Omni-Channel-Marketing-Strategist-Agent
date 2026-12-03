"""Structural and tool assignment tests for the ADK orchestrator and tools."""

from __future__ import annotations

import json

from src.tools import save_content_brief_to_state
from src.workflow import build_orchestrator


def test_orchestrator_structure():
    """Verify the orchestrator is built correctly without requiring an API key."""
    agent = build_orchestrator()

    assert hasattr(agent, "sub_agents"), "Orchestrator missing 'sub_agents' property"
    assert len(agent.sub_agents) == 3
    assert agent.name == "OmniChannel_Strategist_Orchestrator"
    assert [sub.name for sub in agent.sub_agents] == [
        "Market_Research_Agent",
        "Content_Strategist_Agent",
        "Content_Generator_Agent",
    ]


def test_tools_assignment():
    """Verify the Research and Strategist agents have the expected tools assigned."""
    agent = build_orchestrator()

    researcher = agent.sub_agents[0]
    strategist = agent.sub_agents[1]

    assert any(getattr(tool, "name", None) == "google_search" for tool in researcher.tools)
    assert strategist.tools is not None
    assert any(
        getattr(tool, "name", None) == "save_content_brief_to_state"
        for tool in strategist.tools
    ), "Strategist agent should have the save_content_brief_to_state tool assigned."


def test_save_content_brief_tool_handles_fenced_and_invalid_json():
    """Verify SaveBriefTool strips markdown fences and rejects malformed JSON."""
    fenced = """```json
    {
      "campaign_name": "Bakery Loaf Launch",
      "objective": "Drive store visits",
      "target_audience": "Local bread lovers",
      "positioning": "Fresh stone-ground daily loaf",
      "key_message": "Taste neighborhood whole-grain bread baked every morning.",
      "channels": ["linkedin"],
      "tone": "friendly",
      "call_to_action": "Visit us before noon for a warm slice."
    }
    ```"""
    ok_resp = save_content_brief_to_state(fenced)
    parsed = json.loads(ok_resp)
    assert parsed["status"] == "success"
    assert parsed["campaign_name"] == "Bakery Loaf Launch"

    bad_resp = save_content_brief_to_state("{not valid json")
    assert bad_resp.startswith("ERROR:")
