"""Independent LangChain Content Generator Agent."""

from __future__ import annotations

import json
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel

from src.agents.common import SHARED_SAFETY_RULES, create_chat_model
from src.schemas.campaign import SUPPORTED_CHANNELS

GENERATOR_SYSTEM_PROMPT = (
    "You are the Content Generator Agent.\n"
    f"Supported channel identifiers: {list(SUPPORTED_CHANNELS)}\n\n"
    "Tasks:\n"
    "1. Draft one separate, ready-to-review draft for EACH requested channel and NO other channels.\n"
    "2. Adapt format, structure, and tone to each channel:\n"
    "   - linkedin: professional, readable paragraphs, authentic insight, clear CTA.\n"
    "   - x: concise post or clearly numbered short thread.\n"
    "   - blog: title, structured outline or concise draft with headings and CTA.\n"
    "   - email: subject line in title_or_subject, preview/body, and clear CTA.\n"
    "3. Do NOT invent unsupported guarantees, statistics, or testimonials.\n"
    "4. All outputs are drafts for human approval; never claim content was published.\n\n"
    f"{SHARED_SAFETY_RULES}\n\n"
    "Return ONLY valid JSON matching:\n"
    "{\n"
    '  "campaign_name": "string",\n'
    '  "drafts": [\n'
    "    {\n"
    '      "channel": "linkedin|x|blog|email",\n'
    '      "title_or_subject": "string",\n'
    '      "body": "string",\n'
    '      "call_to_action": "string",\n'
    '      "hashtags": ["string"],\n'
    '      "notes": ["string"]\n'
    "    }\n"
    "  ],\n"
    '  "status": "draft"\n'
    "}"
)


def build_generator_prompt(
    campaign_request: dict[str, Any],
    strategy_brief: dict[str, Any] | None,
    requested_channels: list[str],
    quality_review: dict[str, Any] | None = None,
) -> str:
    """Build the user message payload for the Content Generator Agent."""
    request_json = json.dumps(campaign_request or {}, indent=2)
    brief_json = json.dumps(strategy_brief or {}, indent=2)
    revision_block = ""
    if quality_review:
        review_json = json.dumps(quality_review, indent=2)
        revision_block = (
            "\nPrevious Quality Review feedback (address all revision_instructions):\n"
            f"{review_json}\n"
        )
    return (
        f"Campaign request:\n{request_json}\n\n"
        f"Approved strategy brief:\n{brief_json}\n"
        f"{revision_block}\n"
        f"Requested channels ONLY: {requested_channels}\n\n"
        "Draft channel-specific copy ONLY for the requested channels and return ONLY GeneratedContent JSON."
    )


def create_content_generator_agent(
    model: str | BaseChatModel | None = None,
    *,
    allow_deferred: bool = True,
) -> Any:
    """Create an independent LangChain Content Generator Agent."""
    chat_model = create_chat_model(model, allow_deferred=allow_deferred)
    return create_agent(
        model=chat_model,
        tools=[],
        system_prompt=GENERATOR_SYSTEM_PROMPT,
        name="Content_Generator_Agent",
    )
