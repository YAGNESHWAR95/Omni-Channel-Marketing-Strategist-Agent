"""Pydantic schemas and request normalization for the marketing workflow."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

SupportedChannel = Literal["linkedin", "x", "blog", "email"]
SUPPORTED_CHANNELS: tuple[str, ...] = ("linkedin", "x", "blog", "email")

_CHANNEL_ALIASES: dict[str, SupportedChannel] = {
    "linkedin": "linkedin",
    "x": "x",
    "twitter": "x",
    "blog": "blog",
    "article": "blog",
    "email": "email",
    "newsletter": "email",
}


class CampaignValidationError(ValueError):
    """Raised when a user campaign request is empty or missing required fields."""


class CampaignRequest(BaseModel):
    """Normalized and validated campaign request."""

    product_or_service: str = Field(..., min_length=2)
    objective: str = Field(..., min_length=2)
    target_audience: str = Field(..., min_length=2)
    region: str = "Global"
    channels: list[SupportedChannel] = Field(..., min_length=1)
    tone: str = "professional, informative, and authentic"
    offer_or_differentiators: str = ""
    constraints: list[str] = Field(default_factory=list)
    campaign_dates: str = ""
    raw_request: str = ""
    assumptions: list[str] = Field(default_factory=list)

    @field_validator("channels")
    @classmethod
    def _dedupe_channels(cls, value: list[SupportedChannel]) -> list[SupportedChannel]:
        seen: list[SupportedChannel] = []
        for ch in value:
            if ch not in seen:
                seen.append(ch)
        if not seen:
            raise ValueError("At least one valid channel is required.")
        return seen


class ResearchFinding(BaseModel):
    """Single source-backed finding from market research."""

    finding: str = Field(..., min_length=1)
    type: Literal[
        "audience_need",
        "trend",
        "competitor_observation",
        "opportunity",
    ] = "trend"
    confidence: Literal["high", "medium", "low"] = "medium"
    evidence: str = ""
    source_urls: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    """Structured output contract for the Market Research Agent."""

    status: Literal["success", "partial", "insufficient_evidence", "error"] = "success"
    topic: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    findings: list[ResearchFinding] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    accessed_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ContentPlanItem(BaseModel):
    """Single scheduled entry in the campaign content plan."""

    day_or_date: str = Field(..., min_length=1)
    channel: str = Field(..., min_length=1)
    topic: str = Field(..., min_length=1)
    purpose: str = Field(..., min_length=1)


class StrategyBrief(BaseModel):
    """Structured output contract for the Content Strategist Agent."""

    campaign_name: str = Field(..., min_length=1)
    objective: str = Field(..., min_length=1)
    target_audience: str = Field(..., min_length=1)
    positioning: str = Field(..., min_length=1)
    key_message: str = Field(..., min_length=1)
    supporting_points: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    channels: list[str] = Field(..., min_length=1)
    tone: str = Field(..., min_length=1)
    call_to_action: str = Field(..., min_length=1)
    success_metrics: list[str] = Field(default_factory=list)
    content_plan: list[ContentPlanItem] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    claims_to_verify: list[str] = Field(default_factory=list)


class ChannelDraft(BaseModel):
    """Platform-specific marketing content draft."""

    channel: SupportedChannel
    title_or_subject: str = ""
    body: str = Field(..., min_length=1)
    call_to_action: str = ""
    hashtags: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class GeneratedContent(BaseModel):
    """Structured output contract for the Content Generator Agent."""

    campaign_name: str = Field(..., min_length=1)
    drafts: list[ChannelDraft] = Field(default_factory=list)
    status: Literal["draft", "error"] = "draft"


class ReviewResult(BaseModel):
    """Structured output contract for the Quality Review Agent."""

    status: Literal["pass", "revise", "human_review"] = "human_review"
    issues: list[str] = Field(default_factory=list)
    revision_instructions: list[str] = Field(default_factory=list)
    factual_claims_to_verify: list[str] = Field(default_factory=list)
    policy_or_compliance_flags: list[str] = Field(default_factory=list)


class CampaignResult(BaseModel):
    """End-to-end result returned by the orchestrator."""

    status: Literal["completed", "partial", "error"]
    campaign_request: CampaignRequest
    research_report: ResearchReport | None = None
    strategy_brief: StrategyBrief | None = None
    generated_content: GeneratedContent | None = None
    quality_review: ReviewResult | None = None
    review_history: list[ReviewResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    timings_ms: dict[str, float] = Field(default_factory=dict)
    error: str | None = None


def normalize_channels(raw_channels: list[str] | str | None) -> list[SupportedChannel]:
    """Normalize channel names/aliases to supported channel identifiers."""
    if raw_channels is None:
        return []
    if isinstance(raw_channels, str):
        tokens = [t.strip().lower() for t in re.split(r"[,;/&\s]+", raw_channels) if t.strip()]
    else:
        tokens = [str(t).strip().lower() for t in raw_channels if str(t).strip()]

    normalized: list[SupportedChannel] = []
    unsupported: list[str] = []
    for token in tokens:
        mapped = _CHANNEL_ALIASES.get(token)
        if mapped:
            if mapped not in normalized:
                normalized.append(mapped)
        else:
            unsupported.append(token)
    if unsupported and not normalized:
        raise CampaignValidationError(
            f"Unsupported channel(s): {', '.join(unsupported)}. "
            f"Supported channels are: {', '.join(SUPPORTED_CHANNELS)}."
        )
    return normalized


def _extract_channels_from_text(text: str) -> list[SupportedChannel]:
    lowered = text.lower()
    found: list[SupportedChannel] = []
    # Match whole words so 'x' does not match inside unrelated words.
    alias_patterns: tuple[tuple[str, SupportedChannel], ...] = (
        (r"\blinkedin\b", "linkedin"),
        (r"\b(twitter|x)\b", "x"),
        (r"\b(blog|article)\b", "blog"),
        (r"\b(email|newsletter)\b", "email"),
    )
    for pattern, canonical in alias_patterns:
        if re.search(pattern, lowered) and canonical not in found:
            found.append(canonical)
    return found


def parse_campaign_request(raw_input: str | dict[str, Any] | CampaignRequest) -> CampaignRequest:
    """Validate and normalize either a natural-language prompt or structured dict."""
    if isinstance(raw_input, CampaignRequest):
        return raw_input

    if isinstance(raw_input, str):
        text = raw_input.strip()
        if len(text) < 3:
            raise CampaignValidationError(
                "Campaign request cannot be empty. Provide a product/service and marketing goal."
            )
        assumptions: list[str] = []
        channels = _extract_channels_from_text(text)
        if not channels:
            channels = ["linkedin", "x"]
            assumptions.append(
                "No specific channels mentioned; defaulted to ['linkedin', 'x']."
            )
        assumptions.append(
            "Target audience, tone, and region inferred from natural-language request."
        )
        return CampaignRequest(
            product_or_service=text,
            objective=text,
            target_audience="Relevant target customers described in campaign prompt",
            region="Global",
            channels=channels,
            tone="professional, clear, and authentic",
            raw_request=text,
            assumptions=assumptions,
        )

    if isinstance(raw_input, dict):
        product = str(raw_input.get("product_or_service", "")).strip()
        if not product:
            raise CampaignValidationError(
                "Missing required campaign field: 'product_or_service'."
            )
        objective = str(raw_input.get("objective", "")).strip()
        if not objective:
            raise CampaignValidationError(
                "Missing required campaign field: 'objective'."
            )

        assumptions = list(raw_input.get("assumptions") or [])
        audience = str(raw_input.get("target_audience", "")).strip()
        if not audience:
            audience = "Target customers interested in the product/service"
            assumptions.append("Target audience not provided; using general product audience.")

        raw_channels = raw_input.get("channels")
        channels = normalize_channels(raw_channels)
        if not channels:
            channels = ["linkedin", "x"]
            assumptions.append(
                "No channels specified; defaulted to ['linkedin', 'x']."
            )

        tone = str(raw_input.get("tone", "")).strip() or "professional, clear, and authentic"
        region = str(raw_input.get("region", "")).strip() or "Global"
        constraints = [str(c).strip() for c in (raw_input.get("constraints") or []) if str(c).strip()]

        return CampaignRequest(
            product_or_service=product,
            objective=objective,
            target_audience=audience,
            region=region,
            channels=channels,
            tone=tone,
            offer_or_differentiators=str(raw_input.get("offer_or_differentiators", "")).strip(),
            constraints=constraints,
            campaign_dates=str(raw_input.get("campaign_dates", "")).strip(),
            raw_request=str(raw_input.get("raw_request", "")).strip() or f"{product}: {objective}",
            assumptions=assumptions,
        )

    raise CampaignValidationError(
        f"Unsupported campaign request type: {type(raw_input).__name__}."
    )
