"""Automated tests for the Streamlit UI, secrets loading, LangGraph integration, and Markdown export."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

import app as streamlit_app
from src.config.settings import get_api_key, get_tavily_api_key, redact_secrets
from src.graph.workflow import format_campaign_markdown, run_campaign_sync
from src.schemas.campaign import CampaignValidationError
from tests.test_workflow import (
    ScriptedMarketingChatModel,
    _sample_brief,
    _sample_generated,
    _sample_research,
)


APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_streamlit_app_startup():
    """Verify the Streamlit application boots cleanly without exceptions."""
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()

    assert not at.exception
    assert any(
        "Omni-Channel Marketing Strategist Agent" in t.value for t in at.title
    )
    assert len(at.text_input) >= 3
    assert len(at.multiselect) >= 1


def test_streamlit_form_validation_errors(monkeypatch):
    """Verify empty business name, objective, or platform selection triggers clean validation errors."""
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()

    # Empty Business / Product Name
    at.text_input(key="input_business_name").set_value("   ")
    at.main.button[0].click()  # Form submit button ("Generate Campaign")
    at.run()

    assert not at.exception
    assert any("Business / Product Name" in e.value for e in at.error)

    # Empty Campaign Objective
    at.text_input(key="input_business_name").set_value("Artisan Bakery")
    at.text_area(key="input_objective").set_value("  ")
    at.main.button[0].click()
    at.run()

    assert not at.exception
    assert any("Campaign Objective" in e.value for e in at.error)

    # Empty Platform Selection
    at.text_area(key="input_objective").set_value("Promote seasonal bread")
    at.multiselect(key="input_channels").set_value([])
    at.main.button[0].click()
    at.run()

    assert not at.exception
    assert any("at least one target platform" in e.value for e in at.error)


def test_build_campaign_request_from_inputs_validation():
    """Verify helper validation rejects missing required fields directly."""
    with pytest.raises(CampaignValidationError, match="Business / Product Name"):
        streamlit_app.build_campaign_request_from_inputs(
            business_name="",
            objective="Launch",
            target_audience="Buyers",
            region="Global",
            tone="friendly",
            channels=["linkedin"],
        )


def test_streamlit_missing_credentials_handled_gracefully(monkeypatch):
    """Verify Live Campaign mode without GOOGLE_API_KEY displays a clean error without crashing."""
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()

    # Switch sidebar Execution Mode radio to Live Campaign
    at.sidebar.radio[0].set_value("Live Campaign (Gemini + Tavily)")
    at.main.button[0].click()
    at.run()

    assert not at.exception
    assert any("GOOGLE_API_KEY" in e.value for e in at.error)


def test_streamlit_langgraph_execution_rendering_selected_channels_and_reset(monkeypatch):
    """Verify full LangGraph execution, agent state transfer, selected-channel rendering, Markdown export, and reset."""
    monkeypatch.setenv("GOOGLE_API_KEY", "AIzaSyStreamlitMockTestKey123456")

    scripted = ScriptedMarketingChatModel(
        invoke_save_brief_tool=True,
        responses={
            "research": [_sample_research(with_urls=True)],
            "strategist": [_sample_brief(channels=["linkedin", "email"])],
            # Include unrequested 'x' and 'blog' drafts to confirm filtering in pipeline & UI.
            "generator": [_sample_generated(channels=["linkedin", "x", "blog", "email"])],
            "review": [
                {
                    "status": "pass",
                    "issues": ["Minor headline tightening suggested"],
                    "revision_instructions": ["Lead with fresh morning baking schedule"],
                    "factual_claims_to_verify": ["Verify Saturday 7 AM opening"],
                    "policy_or_compliance_flags": [],
                }
            ],
        },
    )

    monkeypatch.setattr("src.graph.workflow.create_chat_model", lambda *args, **kwargs: scripted)

    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()

    # Configure form inputs with ONLY LinkedIn and Email selected
    at.sidebar.radio[0].set_value("Live Campaign (Gemini + Tavily)")
    at.text_input(key="input_business_name").set_value("Neighborhood Bakery")
    at.text_area(key="input_objective").set_value("Drive weekend store visits")
    at.multiselect(key="input_channels").set_value(["linkedin", "email"])
    at.main.button[0].click()
    at.run()

    assert not at.exception
    assert scripted.call_order == ["research", "strategist", "strategist", "generator", "review"]
    assert "https://example.org/bakery-trends" in scripted.seen_prompts["strategist"][0]
    assert "Warm Whole-Grain Morning" in scripted.seen_prompts["generator"][0]

    all_subheaders = [s.value for s in at.subheader]
    all_markdown = "\n".join(m.value for m in at.markdown)

    # Research, audience, strategy, plan, selected channels, review, and improvements rendered
    assert "Market Research & Source URLs" in all_subheaders
    assert "Audience Analysis" in all_subheaders
    assert any(s.startswith("Marketing Strategy:") for s in all_subheaders)
    assert "Campaign Plan" in all_subheaders
    assert "LinkedIn Content" in all_subheaders
    assert "Email Drafts" in all_subheaders
    assert "Quality Review" in all_subheaders
    assert "Improvement Suggestions" in all_subheaders

    # Unselected channels MUST NOT be rendered
    assert "X Content" not in all_subheaders
    assert "Blog Content" not in all_subheaders
    assert "https://example.org/bakery-trends" in all_markdown
    assert "Lead with fresh morning baking schedule" in all_markdown

    # Markdown download output verified
    result = at.session_state["campaign_result"]
    md = format_campaign_markdown(result)
    assert "# Omni-Channel Marketing Campaign Report: Neighborhood Bakery" in md
    assert "https://example.org/bakery-trends" in md
    assert "### LINKEDIN" in md
    assert "### EMAIL" in md
    assert "### X " not in md
    assert "### BLOG" not in md

    # Reset Campaign clears stored result and execution trace
    at.button(key="btn_reset_results").click()
    at.run()
    assert not at.exception
    assert at.session_state["campaign_result"] is None
    assert at.session_state["execution_trace"] == []


def test_streamlit_handles_model_and_search_errors_without_leaking_secrets(monkeypatch):
    """Verify upstream model/search errors render safely in Streamlit without exposing API keys."""
    fake_google = "AIzaSyStreamlitSecretLeakCheck987654"
    fake_tavily = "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"
    monkeypatch.setenv("GOOGLE_API_KEY", fake_google)
    monkeypatch.setenv("TAVILY_API_KEY", fake_tavily)

    def _failing_run(*args: Any, **kwargs: Any):
        raise RuntimeError(f"API error google={fake_google} tavily={fake_tavily}")

    monkeypatch.setattr("src.graph.workflow.run_campaign_sync", _failing_run)

    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    at.sidebar.radio[0].set_value("Live Campaign (Gemini + Tavily)")
    at.main.button[0].click()
    at.run()

    assert not at.exception
    error_text = "\n".join(e.value for e in at.error)
    assert "[REDACTED]" in error_text
    assert fake_google not in error_text
    assert fake_tavily not in error_text


def test_streamlit_secrets_fallback_and_redaction(monkeypatch):
    """Verify credentials can be loaded from Streamlit st.secrets and are redacted in error text."""
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    fake_st_google = "AIzaSyFromStreamlitSecrets1234567"
    fake_st_tavily = "tvly-FromStreamlitSecrets9876543"

    def fake_read_secret(name: str) -> str | None:
        return {
            "GOOGLE_API_KEY": fake_st_google,
            "TAVILY_API_KEY": fake_st_tavily,
        }.get(name)

    monkeypatch.setattr("src.config.settings._read_streamlit_secret", fake_read_secret)

    assert get_api_key() == fake_st_google
    assert get_tavily_api_key() == fake_st_tavily

    redacted = redact_secrets(f"Failure with {fake_st_google} and {fake_st_tavily}")
    assert fake_st_google not in redacted
    assert fake_st_tavily not in redacted
    assert "[REDACTED]" in redacted


def test_stage_streaming_callback_reports_langgraph_nodes():
    """Verify run_campaign_sync streams node progress updates via on_stage_update."""
    seen_nodes: list[str] = []
    llm = ScriptedMarketingChatModel(
        responses={
            "research": [_sample_research()],
            "strategist": [_sample_brief(channels=["linkedin"])],
            "generator": [_sample_generated(channels=["linkedin"])],
            "review": [
                {
                    "status": "pass",
                    "issues": [],
                    "revision_instructions": [],
                    "factual_claims_to_verify": [],
                    "policy_or_compliance_flags": [],
                }
            ],
        }
    )

    result = run_campaign_sync(
        "Promote whole-grain loaf on LinkedIn",
        model=llm,
        include_reviewer=True,
        on_stage_update=lambda node, _state: seen_nodes.append(node),
    )

    assert result.status == "completed"
    assert seen_nodes == [
        "market_research",
        "content_strategist",
        "content_generator",
        "quality_reviewer",
    ]
