"""Structural, independent agent module, and tool tests for LangChain + LangGraph."""

from __future__ import annotations

import json

from src.agents import create_agents
from src.agents.generator_agent import create_content_generator_agent
from src.agents.research_agent import create_market_research_agent
from src.agents.reviewer_agent import create_quality_reviewer_agent
from src.agents.strategist_agent import create_content_strategist_agent
from src.graph.workflow import build_campaign_graph, build_orchestrator
from src.tools.search import (
    create_tavily_search_tool,
    save_content_brief_to_state,
    tavily_search,
)


def test_langgraph_orchestrator_structure():
    """Verify the LangGraph workflow compiles with all four agent nodes without an API key."""
    graph = build_campaign_graph()
    nodes = set(graph.get_graph().nodes.keys())

    assert {
        "market_research",
        "content_strategist",
        "content_generator",
        "quality_reviewer",
    }.issubset(nodes)

    alias_graph = build_orchestrator()
    assert set(alias_graph.get_graph().nodes.keys()) == nodes


def test_independent_langchain_agents_and_tools():
    """Verify each of the four agents can be created independently with expected tools."""
    researcher = create_market_research_agent()
    strategist = create_content_strategist_agent()
    generator = create_content_generator_agent()
    reviewer = create_quality_reviewer_agent()

    for compiled in (researcher, strategist, generator, reviewer):
        assert hasattr(compiled, "ainvoke")
        assert "model" in compiled.get_graph().nodes

    assert "tools" in researcher.get_graph().nodes
    assert "tools" in strategist.get_graph().nodes
    assert "tools" not in generator.get_graph().nodes
    assert "tools" not in reviewer.get_graph().nodes

    researcher2, strategist2, generator2 = create_agents()
    assert researcher2.name == "Market_Research_Agent"
    assert strategist2.name == "Content_Strategist_Agent"
    assert generator2.name == "Content_Generator_Agent"
    assert reviewer.name == "Quality_Reviewer_Agent"

    search_tool = create_tavily_search_tool()
    assert search_tool.name == "tavily_search"
    assert save_content_brief_to_state.name == "save_content_brief_to_state"


def test_tavily_search_handles_missing_api_key_gracefully(monkeypatch):
    """Verify tavily_search returns structured unavailable JSON when TAVILY_API_KEY is absent."""
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    raw = tavily_search.invoke({"query": "artisan whole-grain bakery trends"})
    parsed = json.loads(raw)
    assert parsed["status"] == "unavailable"
    assert parsed["results"] == []
    assert "TAVILY_API_KEY" in parsed["error"]


def test_save_content_brief_tool_handles_fenced_and_invalid_json():
    """Verify save_content_brief_to_state strips markdown fences and rejects malformed JSON."""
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
    ok_resp = save_content_brief_to_state.invoke({"brief_json": fenced})
    parsed = json.loads(ok_resp)
    assert parsed["status"] == "success"
    assert parsed["campaign_name"] == "Bakery Loaf Launch"
    assert parsed["strategy_brief"]["campaign_name"] == "Bakery Loaf Launch"

    bad_resp = save_content_brief_to_state.invoke({"brief_json": "{not valid json"})
    assert bad_resp.startswith("ERROR:")
