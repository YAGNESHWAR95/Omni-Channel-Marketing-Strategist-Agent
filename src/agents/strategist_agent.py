"""Independent LangChain Content Strategist Agent."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from src.agents.common import (
    SHARED_SAFETY_RULES,
    create_chat_model,
    create_tool_error_middleware,
)
from src.tools.search import save_content_brief_to_state

STRATEGIST_SYSTEM_PROMPT = (
    "You are the Content Strategist Agent.\n"
    "Tasks:\n"
    "1. Convert the campaign request and market research into an actionable Strategy Brief.\n"
    "2. Define objective, target audience, positioning, key message, supporting points, "
    "keywords, requested channels only, tone, clear non-deceptive CTA, and success metrics.\n"
    "3. Include a practical content_plan sequence for the requested channels.\n"
    "4. List explicit assumptions and claims_to_verify (do not guarantee ROI or reach).\n"
    "5. Call `save_content_brief_to_state` with the complete JSON string of your Strategy Brief, "
    "then output ONLY that same JSON object (no markdown fences).\n\n"
    f"{SHARED_SAFETY_RULES}\n\n"
    "Required JSON schema:\n"
    "{\n"
    '  "campaign_name": "string",\n'
    '  "objective": "string",\n'
    '  "target_audience": "string",\n'
    '  "positioning": "string",\n'
    '  "key_message": "string",\n'
    '  "supporting_points": ["string"],\n'
    '  "keywords": ["string"],\n'
    '  "channels": ["linkedin"],\n'
    '  "tone": "string",\n'
    '  "call_to_action": "string",\n'
    '  "success_metrics": ["string"],\n'
    '  "content_plan": [\n'
    '    {"day_or_date": "Day 1", "channel": "linkedin", "topic": "string", "purpose": "string"}\n'
    "  ],\n"
    '  "assumptions": ["string"],\n'
    '  "claims_to_verify": ["string"]\n'
    "}"
)


def build_strategist_prompt(
    campaign_request: dict[str, Any],
    research_report: dict[str, Any] | None,
    requested_channels: list[str],
) -> str:
    """Build the user message payload for the Content Strategist Agent."""
    request_json = json.dumps(campaign_request or {}, indent=2)
    research_json = json.dumps(research_report or {}, indent=2)
    return (
        f"Campaign request:\n{request_json}\n\n"
        f"Market research report:\n{research_json}\n\n"
        f"Requested channels (generate strategy ONLY for these): {requested_channels}\n\n"
        "Call `save_content_brief_to_state` with your StrategyBrief JSON, "
        "then return ONLY the StrategyBrief JSON."
    )


def create_content_strategist_agent(
    model: str | BaseChatModel | None = None,
    tools: Sequence[BaseTool | Any] | None = None,
    *,
    allow_deferred: bool = True,
) -> Any:
    """Create an independent LangChain Content Strategist Agent."""
    chat_model = create_chat_model(model, allow_deferred=allow_deferred)
    resolved_tools = list(tools) if tools is not None else [save_content_brief_to_state]
    return create_agent(
        model=chat_model,
        tools=resolved_tools,
        system_prompt=STRATEGIST_SYSTEM_PROMPT,
        middleware=[create_tool_error_middleware()],
        name="Content_Strategist_Agent",
    )
