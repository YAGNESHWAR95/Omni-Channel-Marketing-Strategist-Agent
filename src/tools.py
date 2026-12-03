"""Custom ADK tools for persisting validated campaign artifacts to session state."""

from __future__ import annotations

import json
from typing import Optional

from google.adk.tools import FunctionTool, ToolContext

from src.config import configure_logging
from src.validation import OutputParseError, parse_strategy_brief

logger = configure_logging()


def save_content_brief_to_state(
    brief_json: str,
    tool_context: Optional[ToolContext] = None,
) -> str:
    """Validate a JSON strategy brief and save it into ADK session state."""
    try:
        requested_channels = None
        if tool_context is not None:
            requested_channels = tool_context.state.get("requested_channels")

        brief, warnings = parse_strategy_brief(
            brief_json, requested_channels=requested_channels
        )

        if tool_context is not None:
            tool_context.state["strategy_brief"] = brief.model_dump()
            existing_warnings = list(tool_context.state.get("warnings") or [])
            for warning in warnings:
                if warning not in existing_warnings:
                    existing_warnings.append(warning)
            tool_context.state["warnings"] = existing_warnings

        logger.info(
            "Saved validated strategy brief for campaign '%s' (channels=%s).",
            brief.campaign_name,
            brief.channels,
        )
        return json.dumps(
            {
                "status": "success",
                "message": "Strategy brief validated and saved to session state.",
                "campaign_name": brief.campaign_name,
                "channels": brief.channels,
            }
        )
    except OutputParseError as exc:
        logger.warning("Strategy brief validation failed: %s", exc)
        return f"ERROR: Invalid strategy brief JSON. {exc}"
    except Exception as exc:
        logger.error("Unexpected error saving strategy brief: %s", exc)
        return f"ERROR: Failed to save brief. {exc}"


SaveBriefTool = FunctionTool(save_content_brief_to_state)
