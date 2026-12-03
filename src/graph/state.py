"""Explicit shared LangGraph state definition for the marketing campaign workflow."""

from __future__ import annotations

from typing import Any, TypedDict


class CampaignGraphState(TypedDict, total=False):
    """Explicit shared state passed across LangGraph nodes."""

    campaign_request: dict[str, Any]
    requested_channels: list[str]
    research_report: dict[str, Any] | None
    strategy_brief: dict[str, Any] | None
    generated_content: dict[str, Any] | None
    quality_review: dict[str, Any] | None
    review_history: list[dict[str, Any]]
    revision_count: int
    max_revisions: int
    include_reviewer: bool
    warnings: list[str]
    tool_errors: list[str]
    research_error: str | None
    strategy_error: str | None
    generation_error: str | None
    review_error: str | None
    timings_ms: dict[str, float]
