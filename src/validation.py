"""Boundary parsing and schema validation helpers for agent outputs."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

from pydantic import ValidationError

from src.schemas.campaign import (
    GeneratedContent,
    ResearchReport,
    ReviewResult,
    StrategyBrief,
    normalize_channels,
)


class OutputParseError(ValueError):
    """Raised when an agent output cannot be parsed or validated against its contract."""


def strip_markdown_fences(raw_text: str) -> str:
    """Remove surrounding markdown code fences from an LLM response if present."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def extract_json_object(raw: Any) -> dict[str, Any]:
    """Extract and parse a JSON object from a dict or text payload."""
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        raise OutputParseError("Agent returned an empty response instead of JSON.")

    cleaned = strip_markdown_fences(raw)
    try:
        parsed = json.loads(cleaned, strict=False)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Fallback: locate the outermost JSON object if prose surrounded the JSON.
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0), strict=False)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise OutputParseError(f"Output contained malformed JSON: {exc}") from exc

    raise OutputParseError("Output was not valid JSON.")


def is_valid_http_url(url: str) -> bool:
    """Return True if the string is a syntactically valid http(s) URL."""
    if not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def parse_research_report(
    raw: Any, fallback_topic: str = "Campaign Research"
) -> tuple[ResearchReport, list[str]]:
    """Validate and normalize the Market Research Agent output."""
    warnings: list[str] = []
    if isinstance(raw, ResearchReport):
        report = raw
    else:
        data = extract_json_object(raw)
        if "topic" not in data or not str(data.get("topic", "")).strip():
            data["topic"] = fallback_topic
        if "summary" not in data or not str(data.get("summary", "")).strip():
            data["summary"] = "Research summary unavailable."
        try:
            report = ResearchReport.model_validate(data)
        except ValidationError as exc:
            raise OutputParseError(f"Invalid ResearchReport schema: {exc}") from exc

    # Filter invalid URLs without fabricating replacements.
    valid_urls_total = 0
    for finding in report.findings:
        cleaned_urls = []
        for url in finding.source_urls:
            if is_valid_http_url(url):
                cleaned_urls.append(url.strip())
            else:
                warnings.append(f"Dropped invalid research source URL: {url!r}")
        finding.source_urls = cleaned_urls
        valid_urls_total += len(cleaned_urls)

    if not report.findings:
        if report.status == "success":
            report.status = "insufficient_evidence"
        warnings.append("Market research returned no findings; verify market context manually.")
    elif valid_urls_total == 0:
        warnings.append(
            "Research findings lack verified source URLs; treat claims as unverified hypotheses."
        )

    return report, warnings


def _coerce_legacy_brief_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize legacy prompt keys (e.g. topic/target_platform) into StrategyBrief."""
    normalized = dict(data)
    if "campaign_name" not in normalized and "topic" in normalized:
        normalized["campaign_name"] = str(normalized["topic"])
    if "objective" not in normalized:
        normalized["objective"] = normalized.get("campaign_name", "Campaign objective")
    if "target_audience" not in normalized:
        normalized["target_audience"] = "Target customers"
    if "positioning" not in normalized:
        normalized["positioning"] = normalized.get("objective", "Value-focused positioning")
    if "key_message" not in normalized:
        points = normalized.get("main_talking_points") or normalized.get("supporting_points") or []
        normalized["key_message"] = points[0] if points else normalized.get("campaign_name", "Key message")
    if "supporting_points" not in normalized and "main_talking_points" in normalized:
        normalized["supporting_points"] = list(normalized["main_talking_points"] or [])
    if "channels" not in normalized and "target_platform" in normalized:
        normalized["channels"] = normalize_channels(str(normalized["target_platform"])) or [
            str(normalized["target_platform"]).strip().lower()
        ]
    if "tone" not in normalized:
        normalized["tone"] = "professional and clear"
    return normalized


def parse_strategy_brief(
    raw: Any, requested_channels: list[str] | None = None
) -> tuple[StrategyBrief, list[str]]:
    """Validate and normalize the Content Strategist Agent output."""
    warnings: list[str] = []
    if isinstance(raw, StrategyBrief):
        brief = raw
    else:
        data = extract_json_object(raw)
        data = _coerce_legacy_brief_fields(data)
        try:
            brief = StrategyBrief.model_validate(data)
        except ValidationError as exc:
            raise OutputParseError(f"Invalid StrategyBrief schema: {exc}") from exc

    if requested_channels:
        normalized_brief_channels = normalize_channels(brief.channels)
        filtered = [ch for ch in normalized_brief_channels if ch in requested_channels]
        if len(filtered) != len(normalized_brief_channels):
            warnings.append(
                "Strategy brief included unrequested channels; filtered to requested channels."
            )
        brief.channels = filtered or list(requested_channels)

    return brief, warnings


def parse_generated_content(
    raw: Any, requested_channels: list[str]
) -> tuple[GeneratedContent, list[str]]:
    """Validate generated drafts and enforce strict requested-channel filtering."""
    warnings: list[str] = []
    if isinstance(raw, GeneratedContent):
        content = raw
    else:
        data = extract_json_object(raw)
        try:
            content = GeneratedContent.model_validate(data)
        except ValidationError as exc:
            raise OutputParseError(f"Invalid GeneratedContent schema: {exc}") from exc

    requested_set = set(requested_channels)
    filtered_drafts = []
    dropped_channels = []
    for draft in content.drafts:
        if draft.channel in requested_set:
            filtered_drafts.append(draft)
        else:
            dropped_channels.append(draft.channel)

    if dropped_channels:
        warnings.append(
            f"Filtered out unrequested channel draft(s): {', '.join(dropped_channels)}."
        )

    present_channels = {d.channel for d in filtered_drafts}
    missing_channels = [ch for ch in requested_channels if ch not in present_channels]
    if missing_channels:
        warnings.append(
            f"Missing draft(s) for requested channel(s): {', '.join(missing_channels)}."
        )

    content.drafts = filtered_drafts
    return content, warnings


def parse_review_result(raw: Any) -> tuple[ReviewResult, list[str]]:
    """Validate the Quality Review Agent output."""
    warnings: list[str] = []
    if isinstance(raw, ReviewResult):
        review = raw
    else:
        data = extract_json_object(raw)
        try:
            review = ReviewResult.model_validate(data)
        except ValidationError as exc:
            raise OutputParseError(f"Invalid ReviewResult schema: {exc}") from exc

    if review.policy_or_compliance_flags:
        warnings.append(
            "Quality review raised policy/compliance flags; human approval required."
        )
    return review, warnings
