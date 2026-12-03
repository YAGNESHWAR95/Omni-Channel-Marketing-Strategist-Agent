"""Unit tests for request normalization, schema boundaries, credentials, and redaction."""

from __future__ import annotations

import logging

import pytest

from main import main as cli_main
from src.config.settings import (
    ConfigurationError,
    configure_logging,
    redact_secrets,
    validate_credentials,
)
from src.schemas.campaign import CampaignValidationError, parse_campaign_request
from src.validation import (
    OutputParseError,
    parse_generated_content,
    parse_research_report,
    parse_review_result,
    parse_strategy_brief,
)


def test_parse_valid_structured_campaign_request():
    req = parse_campaign_request(
        {
            "product_or_service": "Seasonal whole-grain loaf",
            "objective": "Encourage weekend bakery store visits",
            "target_audience": "Local neighborhood shoppers",
            "channels": ["LinkedIn", "Twitter"],
            "tone": "friendly and community-focused",
        }
    )
    assert req.product_or_service == "Seasonal whole-grain loaf"
    assert req.channels == ["linkedin", "x"]


def test_parse_natural_language_campaign_request_extracts_channels():
    req = parse_campaign_request(
        "Promote our reusable coffee cup via LinkedIn and Email to eco-conscious commuters."
    )
    assert req.channels == ["linkedin", "email"]
    assert req.assumptions


def test_missing_required_campaign_fields_raise_validation_error():
    with pytest.raises(CampaignValidationError, match="empty"):
        parse_campaign_request("   ")

    with pytest.raises(CampaignValidationError, match="product_or_service"):
        parse_campaign_request({"objective": "Increase signups"})

    with pytest.raises(CampaignValidationError, match="objective"):
        parse_campaign_request({"product_or_service": "Solar Charger"})

    with pytest.raises(CampaignValidationError, match="Unsupported channel"):
        parse_campaign_request(
            {
                "product_or_service": "Solar Charger",
                "objective": "Launch campaign",
                "channels": ["tiktok"],
            }
        )


def test_missing_and_placeholder_api_credentials(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ConfigurationError, match="GOOGLE_API_KEY"):
        validate_credentials()

    monkeypatch.setenv("GOOGLE_API_KEY", "replace_with_your_own_key")
    with pytest.raises(ConfigurationError, match="GOOGLE_API_KEY"):
        validate_credentials()

    exit_code = cli_main(["--goal", "Promote bakery loaf"])
    assert exit_code == 1


def test_research_empty_findings_and_missing_urls():
    empty_report, warnings = parse_research_report(
        {
            "status": "success",
            "topic": "Whole-grain bakery",
            "summary": "No search hits returned.",
            "findings": [],
            "limitations": ["Search returned zero matches."],
        }
    )
    assert empty_report.status == "insufficient_evidence"
    assert any("no findings" in w.lower() for w in warnings)

    no_url_report, no_url_warnings = parse_research_report(
        {
            "status": "success",
            "topic": "Whole-grain bakery",
            "summary": "General observation without URLs.",
            "findings": [
                {
                    "finding": "Local shoppers value fresh ingredients.",
                    "type": "audience_need",
                    "confidence": "low",
                    "evidence": "Model observation only",
                    "source_urls": ["not-a-valid-url"],
                }
            ],
        }
    )
    assert no_url_report.findings[0].source_urls == []
    assert any("Dropped invalid research source URL" in w for w in no_url_warnings)
    assert any("lack verified source URLs" in w for w in no_url_warnings)


def test_strategist_malformed_json_raises_output_parse_error():
    with pytest.raises(OutputParseError):
        parse_strategy_brief("Here is my thoughts without any JSON.")

    with pytest.raises(OutputParseError):
        parse_strategy_brief('{"campaign_name": "Broken", ')


def test_extract_json_object_allows_unescaped_newlines_in_strings():
    raw_with_newline = (
        '{"status": "insufficient_evidence", "topic": "Bread", '
        '"summary": "Line one\nLine two", "findings": [], "limitations": ["No key"]}'
    )
    report, _ = parse_research_report(raw_with_newline)
    assert report.status == "insufficient_evidence"
    assert "Line one" in report.summary


def test_generated_content_filters_unrequested_channels():
    raw = {
        "campaign_name": "Bakery Launch",
        "drafts": [
            {
                "channel": "linkedin",
                "title_or_subject": "Fresh Whole-Grain Loaf",
                "body": "Visit our neighborhood bakery this weekend.",
                "call_to_action": "Stop by Saturday morning.",
                "hashtags": ["#LocalBakery"],
            },
            {
                "channel": "x",
                "title_or_subject": "Tweet",
                "body": "Unrequested X post.",
                "call_to_action": "Visit now.",
            },
        ],
    }
    content, warnings = parse_generated_content(raw, requested_channels=["linkedin"])
    assert [d.channel for d in content.drafts] == ["linkedin"]
    assert any("unrequested channel" in w.lower() for w in warnings)


def test_review_result_validation_flags_compliance():
    review, warnings = parse_review_result(
        {
            "status": "human_review",
            "issues": ["Needs nutrition claim check"],
            "revision_instructions": ["Remove unverified health claim"],
            "factual_claims_to_verify": ["100% organic flour"],
            "policy_or_compliance_flags": ["Potential health claim"],
        }
    )
    assert review.status == "human_review"
    assert any("policy/compliance" in w.lower() for w in warnings)


def test_secrets_are_redacted_from_logs_and_errors(monkeypatch, caplog):
    fake_secret = "AIzaSyTestSecretKey1234567890ABCD"
    fake_tavily = "tvly-TestTavilySecretKey1234567890"
    monkeypatch.setenv("GOOGLE_API_KEY", fake_secret)
    monkeypatch.setenv("TAVILY_API_KEY", fake_tavily)

    redacted = redact_secrets(f"Request failed using key={fake_secret} and tavily={fake_tavily}")
    assert fake_secret not in redacted
    assert fake_tavily not in redacted
    assert "[REDACTED]" in redacted

    logger = configure_logging(logging.INFO)
    with caplog.at_level(logging.INFO, logger="omni_channel_agent"):
        logger.info("Using credentials %s and %s in test", fake_secret, fake_tavily)

    assert fake_secret not in caplog.text
    assert fake_tavily not in caplog.text
    assert "[REDACTED]" in caplog.text
