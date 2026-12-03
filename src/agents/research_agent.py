"""Independent LangChain Market Research Agent using Tavily Search."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from src.agents.common import (
    SHARED_SAFETY_RULES,
    create_chat_model,
    create_tool_error_middleware,
)
from src.tools.search import create_tavily_search_tool

RESEARCH_SYSTEM_PROMPT = (
    "You are the Market Research Agent for an omni-channel marketing campaign.\n"
    "Tasks:\n"
    "1. Use the `tavily_search` tool to gather current, relevant market context, "
    "audience needs, trends, and competitor observations for this product and market.\n"
    "2. Summarize up to 5 concrete findings.\n"
    "3. Include real http/https source URLs returned by search for externally sourced claims.\n"
    "4. If search returns no useful results, is unavailable, or fails, set status to "
    "'insufficient_evidence' or 'error' and list the limitation instead of guessing.\n\n"
    f"{SHARED_SAFETY_RULES}\n\n"
    "Return ONLY valid JSON (no markdown fences) matching this exact structure:\n"
    "{\n"
    '  "status": "success|partial|insufficient_evidence|error",\n'
    '  "topic": "string",\n'
    '  "summary": "string",\n'
    '  "findings": [\n'
    "    {\n"
    '      "finding": "string",\n'
    '      "type": "audience_need|trend|competitor_observation|opportunity",\n'
    '      "confidence": "high|medium|low",\n'
    '      "evidence": "string",\n'
    '      "source_urls": ["https://example.com"]\n'
    "    }\n"
    "  ],\n"
    '  "limitations": ["string"],\n'
    '  "accessed_at": "ISO-8601 UTC timestamp"\n'
    "}"
)


def build_research_prompt(campaign_request: dict[str, Any]) -> str:
    """Build the user message payload for the Market Research Agent."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    request_json = json.dumps(campaign_request or {}, indent=2)
    return (
        f"Current UTC date: {today}\n"
        f"Campaign request:\n{request_json}\n\n"
        "Run market research using your search tool and return ONLY the ResearchReport JSON."
    )


def create_market_research_agent(
    model: str | BaseChatModel | None = None,
    search_tool: BaseTool | Any | None = None,
    *,
    allow_deferred: bool = True,
) -> Any:
    """Create an independent LangChain Market Research Agent with Tavily Search."""
    chat_model = create_chat_model(model, allow_deferred=allow_deferred)
    resolved_search = search_tool if search_tool is not None else create_tavily_search_tool()
    return create_agent(
        model=chat_model,
        tools=[resolved_search],
        system_prompt=RESEARCH_SYSTEM_PROMPT,
        middleware=[create_tool_error_middleware()],
        name="Market_Research_Agent",
    )
