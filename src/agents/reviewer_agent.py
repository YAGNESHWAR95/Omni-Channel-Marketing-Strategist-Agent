"""Independent LangChain Quality Reviewer Agent."""

from __future__ import annotations

import json
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel

from src.agents.common import SHARED_SAFETY_RULES, create_chat_model

REVIEWER_SYSTEM_PROMPT = (
    "You are the Quality Review Agent.\n"
    "Evaluate the drafts strictly for:\n"
    "1. Alignment with campaign objective, audience, tone, and strategy brief.\n"
    "2. Only requested channels were generated.\n"
    "3. Factual support from research (flag any unsupported claims to verify).\n"
    "4. Clarity, readability, channel suitability, and non-deceptive CTA.\n"
    "5. Policy, privacy, or compliance concerns.\n\n"
    "Set status to:\n"
    "- 'pass' if drafts are strong and compliant.\n"
    "- 'revise' if specific actionable edits can fix issues.\n"
    "- 'human_review' if unsupported claims, missing evidence, or compliance risks remain.\n\n"
    f"{SHARED_SAFETY_RULES}\n\n"
    "Return ONLY valid JSON matching:\n"
    "{\n"
    '  "status": "pass|revise|human_review",\n'
    '  "issues": ["string"],\n'
    '  "revision_instructions": ["string"],\n'
    '  "factual_claims_to_verify": ["string"],\n'
    '  "policy_or_compliance_flags": ["string"]\n'
    "}"
)


def build_reviewer_prompt(
    campaign_request: dict[str, Any],
    research_report: dict[str, Any] | None,
    strategy_brief: dict[str, Any] | None,
    generated_content: dict[str, Any] | None,
) -> str:
    """Build the user message payload for the Quality Reviewer Agent."""
    return (
        f"Campaign request:\n{json.dumps(campaign_request or {}, indent=2)}\n\n"
        f"Research report:\n{json.dumps(research_report or {}, indent=2)}\n\n"
        f"Strategy brief:\n{json.dumps(strategy_brief or {}, indent=2)}\n\n"
        f"Generated drafts:\n{json.dumps(generated_content or {}, indent=2)}\n\n"
        "Evaluate the drafts strictly and return ONLY ReviewResult JSON."
    )


def create_quality_reviewer_agent(
    model: str | BaseChatModel | None = None,
    *,
    allow_deferred: bool = True,
) -> Any:
    """Create an independent LangChain Quality Reviewer Agent."""
    chat_model = create_chat_model(model, allow_deferred=allow_deferred)
    return create_agent(
        model=chat_model,
        tools=[],
        system_prompt=REVIEWER_SYSTEM_PROMPT,
        name="Quality_Reviewer_Agent",
    )
