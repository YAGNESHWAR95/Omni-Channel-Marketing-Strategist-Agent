"""LangChain tools for Tavily web search and validated brief persistence."""

from __future__ import annotations

import json
from typing import Any, Literal

from langchain_core.tools import BaseTool, tool
from pydantic import SecretStr

from src.config.settings import configure_logging, get_tavily_api_key, redact_secrets
from src.validation import OutputParseError, parse_strategy_brief

logger = configure_logging()


def _execute_tavily_query(
    *,
    api_key: str,
    query: str,
    max_results: int,
    topic: Literal["general", "news", "finance"],
) -> Any:
    """Run Tavily search via `langchain-tavily` when installed, or `tavily-python` fallback."""
    try:
        from langchain_tavily import TavilySearch
        from langchain_tavily._utilities import TavilySearchAPIWrapper

        wrapper = TavilySearchAPIWrapper(tavily_api_key=SecretStr(api_key))
        client = TavilySearch(
            max_results=max_results,
            topic=topic,
            api_wrapper=wrapper,
        )
        return client.invoke({"query": query})
    except ImportError:
        from tavily import TavilyClient

        client = TavilyClient(api_key=api_key)
        return client.search(query=query, max_results=max_results, topic=topic)


@tool("tavily_search")
def tavily_search(
    query: str,
    max_results: int = 5,
    topic: Literal["general", "news", "finance"] = "general",
) -> str:
    """Search the web via Tavily for market trends, audience needs, and competitor context."""
    api_key = get_tavily_api_key()
    if not api_key:
        msg = (
            "TAVILY_API_KEY is not configured. Set TAVILY_API_KEY in .env "
            "or Streamlit secrets to enable live Tavily web search."
        )
        logger.warning(msg)
        return json.dumps(
            {
                "status": "unavailable",
                "query": query,
                "results": [],
                "error": msg,
            }
        )

    try:
        bounded_results = max(1, min(int(max_results), 10))
        raw_result = _execute_tavily_query(
            api_key=api_key,
            query=query,
            max_results=bounded_results,
            topic=topic,
        )
        if isinstance(raw_result, str):
            return raw_result
        return json.dumps(raw_result, default=str)
    except Exception as exc:
        safe_err = redact_secrets(str(exc))
        logger.warning("Tavily search failed for query %r: %s", query, safe_err)
        return json.dumps(
            {
                "status": "error",
                "query": query,
                "results": [],
                "error": safe_err,
            }
        )


def create_tavily_search_tool() -> BaseTool:
    """Return the configured LangChain Tavily search tool."""
    return tavily_search


@tool("save_content_brief_to_state")
def save_content_brief_to_state(brief_json: str) -> str:
    """Validate a JSON strategy brief against the StrategyBrief schema before state storage."""
    try:
        brief, warnings = parse_strategy_brief(brief_json)
        logger.info(
            "Validated strategy brief for campaign '%s' (channels=%s).",
            brief.campaign_name,
            brief.channels,
        )
        return json.dumps(
            {
                "status": "success",
                "message": "Strategy brief validated and ready for shared state.",
                "campaign_name": brief.campaign_name,
                "channels": brief.channels,
                "warnings": warnings,
                "strategy_brief": brief.model_dump(),
            }
        )
    except OutputParseError as exc:
        safe_err = redact_secrets(str(exc))
        logger.warning("Strategy brief validation failed: %s", safe_err)
        return f"ERROR: Invalid strategy brief JSON. {safe_err}"
    except Exception as exc:
        safe_err = redact_secrets(str(exc))
        logger.error("Unexpected error saving strategy brief: %s", safe_err)
        return f"ERROR: Failed to save brief. {safe_err}"
