"""LangChain agent package exports."""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from src.agents.common import (
    SHARED_SAFETY_RULES,
    DemoShowcaseChatModel,
    create_chat_model,
    extract_agent_response_text,
    inspect_tool_messages,
    make_user_message,
    message_content_to_text,
)
from src.agents.generator_agent import (
    GENERATOR_SYSTEM_PROMPT,
    build_generator_prompt,
    create_content_generator_agent,
)
from src.agents.research_agent import (
    RESEARCH_SYSTEM_PROMPT,
    build_research_prompt,
    create_market_research_agent,
)
from src.agents.reviewer_agent import (
    REVIEWER_SYSTEM_PROMPT,
    build_reviewer_prompt,
    create_quality_reviewer_agent,
)
from src.agents.strategist_agent import (
    STRATEGIST_SYSTEM_PROMPT,
    build_strategist_prompt,
    create_content_strategist_agent,
)


def create_agents(
    model: str | BaseChatModel | None = None,
    search_tool: BaseTool | Any | None = None,
    *,
    allow_deferred: bool = True,
) -> tuple[Any, Any, Any]:
    """Create fresh instances of the three core LangChain agents."""
    return (
        create_market_research_agent(
            model=model,
            search_tool=search_tool,
            allow_deferred=allow_deferred,
        ),
        create_content_strategist_agent(
            model=model,
            allow_deferred=allow_deferred,
        ),
        create_content_generator_agent(
            model=model,
            allow_deferred=allow_deferred,
        ),
    )


def create_review_agent(
    model: str | BaseChatModel | None = None,
    *,
    allow_deferred: bool = True,
) -> Any:
    """Create a fresh Quality Reviewer Agent for evaluating generated drafts."""
    return create_quality_reviewer_agent(model=model, allow_deferred=allow_deferred)


__all__ = [
    "DemoShowcaseChatModel",
    "GENERATOR_SYSTEM_PROMPT",
    "RESEARCH_SYSTEM_PROMPT",
    "REVIEWER_SYSTEM_PROMPT",
    "SHARED_SAFETY_RULES",
    "STRATEGIST_SYSTEM_PROMPT",
    "build_generator_prompt",
    "build_research_prompt",
    "build_reviewer_prompt",
    "build_strategist_prompt",
    "create_agents",
    "create_chat_model",
    "create_content_generator_agent",
    "create_content_strategist_agent",
    "create_market_research_agent",
    "create_quality_reviewer_agent",
    "create_review_agent",
    "extract_agent_response_text",
    "inspect_tool_messages",
    "make_user_message",
    "message_content_to_text",
]
