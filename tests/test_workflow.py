"""Deterministic end-to-end LangGraph orchestration tests with mocked LangChain chat model and tools."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import BaseTool, tool
from pydantic import Field

from src.agents.common import message_content_to_text
from src.graph.state import CampaignGraphState
from src.graph.workflow import (
    format_campaign_markdown,
    format_campaign_result,
    run_campaign_sync,
)


class ScriptedMarketingChatModel(BaseChatModel):
    """Deterministic fake LangChain BaseChatModel that records calls and returns scripted responses."""

    model: str = "gemini-3.5-flash-lite"
    responses: dict[str, list[dict[str, Any] | str]] = Field(default_factory=dict)
    call_order: list[str] = Field(default_factory=list)
    seen_prompts: dict[str, list[str]] = Field(default_factory=dict)
    invoke_search_tool: bool = False
    invoke_save_brief_tool: bool = False

    @property
    def _llm_type(self) -> str:
        return "scripted-marketing-chat-model"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Any | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> ScriptedMarketingChatModel:
        del tools, tool_choice, kwargs
        return self

    @staticmethod
    def _detect_stage(messages: list[BaseMessage]) -> str:
        system_text = "\n".join(
            message_content_to_text(m.content)
            for m in messages
            if isinstance(m, SystemMessage)
        )
        if "Market Research Agent" in system_text:
            return "research"
        if "Content Strategist Agent" in system_text:
            return "strategist"
        if "Content Generator Agent" in system_text:
            return "generator"
        if "Quality Review Agent" in system_text:
            return "review"
        return "unknown"

    @staticmethod
    def _full_prompt_text(messages: list[BaseMessage]) -> str:
        return "\n".join(message_content_to_text(m.content) for m in messages)

    @staticmethod
    def _has_tool_response(messages: list[BaseMessage]) -> bool:
        return any(isinstance(m, ToolMessage) for m in messages)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        del stop, run_manager, kwargs
        stage = self._detect_stage(messages)
        self.call_order.append(stage)
        self.seen_prompts.setdefault(stage, []).append(self._full_prompt_text(messages))

        has_tool_reply = self._has_tool_response(messages)

        if stage == "research" and self.invoke_search_tool and not has_tool_reply:
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "mock_search",
                                    "args": {"query": "whole-grain bakery trends"},
                                    "id": "call_search_1",
                                    "type": "tool_call",
                                }
                            ],
                        )
                    )
                ]
            )

        queue = self.responses.get(stage, [])
        payload = queue.pop(0) if len(queue) > 1 else (queue[0] if queue else "{}")
        payload_text = payload if isinstance(payload, str) else json.dumps(payload)

        if stage == "strategist" and self.invoke_save_brief_tool and not has_tool_reply:
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "save_content_brief_to_state",
                                    "args": {"brief_json": payload_text},
                                    "id": "call_save_brief_1",
                                    "type": "tool_call",
                                }
                            ],
                        )
                    )
                ]
            )

        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=payload_text))]
        )


def _sample_research(with_urls: bool = True) -> dict[str, Any]:
    return {
        "status": "success",
        "topic": "Seasonal whole-grain loaf",
        "summary": "Local buyers seek fresh artisanal whole-grain options with transparent ingredients.",
        "findings": [
            {
                "finding": "Neighborhood consumers prioritize freshness and local grain sourcing.",
                "type": "audience_need",
                "confidence": "high",
                "evidence": "Regional bakery consumer trend report",
                "source_urls": (
                    ["https://example.org/bakery-trends"] if with_urls else []
                ),
            }
        ],
        "limitations": [],
        "accessed_at": "2026-12-03T17:00:00Z",
    }


def _sample_brief(channels: list[str] | None = None) -> dict[str, Any]:
    return {
        "campaign_name": "Warm Whole-Grain Morning",
        "objective": "Drive weekend bakery visits for the new seasonal whole-grain loaf.",
        "target_audience": "Local bread enthusiasts and families",
        "positioning": "Stone-ground daily loaf baked in small neighborhood batches.",
        "key_message": "Freshly milled seasonal whole-grain bread, baked warm every morning.",
        "supporting_points": [
            "Baked fresh before 7 AM",
            "Locally sourced whole grains",
        ],
        "keywords": ["whole-grain loaf", "artisan bakery", "fresh bread"],
        "channels": channels or ["linkedin", "email"],
        "tone": "friendly and community-focused",
        "call_to_action": "Visit the bakery this Saturday morning for a fresh loaf.",
        "success_metrics": ["Weekend store foot traffic", "Email click-through rate"],
        "content_plan": [
            {
                "day_or_date": "Day 1",
                "channel": "linkedin",
                "topic": "Behind the grain",
                "purpose": "Awareness",
            }
        ],
        "assumptions": ["Local weekend foot traffic peaks Saturday morning."],
        "claims_to_verify": ["Confirm Saturday baking schedule with head baker."],
    }


def _sample_generated(channels: list[str] | None = None) -> dict[str, Any]:
    target = channels or ["linkedin", "email"]
    drafts = []
    for ch in target:
        drafts.append(
            {
                "channel": ch,
                "title_or_subject": f"Seasonal Whole-Grain Loaf ({ch})",
                "body": f"Draft copy for {ch}: Freshly baked seasonal whole-grain loaf.",
                "call_to_action": "Stop by the bakery this Saturday morning.",
                "hashtags": ["#WholeGrain", "#LocalBakery"] if ch != "email" else [],
                "notes": ["Draft pending human review"],
            }
        )
    return {
        "campaign_name": "Warm Whole-Grain Morning",
        "drafts": drafts,
        "status": "draft",
    }


def test_campaign_graph_state_contract():
    """Verify explicit shared LangGraph state keys are declared in CampaignGraphState."""
    annotations = CampaignGraphState.__annotations__
    for key in (
        "campaign_request",
        "requested_channels",
        "research_report",
        "strategy_brief",
        "generated_content",
        "quality_review",
        "review_history",
        "warnings",
    ):
        assert key in annotations


def test_full_sequential_handoff_and_channel_filtering():
    """Verify research -> strategist -> generator -> review order and shared LangGraph state handoff."""
    llm = ScriptedMarketingChatModel(
        invoke_save_brief_tool=True,
        responses={
            "research": [_sample_research()],
            "strategist": [_sample_brief(channels=["linkedin", "email"])],
            # Intentionally include an unrequested 'x' draft to verify strict filtering.
            "generator": [_sample_generated(channels=["linkedin", "x"])],
            "review": [
                {
                    "status": "pass",
                    "issues": [],
                    "revision_instructions": [],
                    "factual_claims_to_verify": ["Confirm baking time"],
                    "policy_or_compliance_flags": [],
                }
            ],
        },
    )

    result = run_campaign_sync(
        {
            "product_or_service": "Seasonal whole-grain loaf",
            "objective": "Encourage store visits",
            "target_audience": "Local customers",
            "channels": ["linkedin"],
            "tone": "friendly",
        },
        model=llm,
        include_reviewer=True,
    )

    assert result.status == "completed"
    # Strategist called twice due to save_content_brief_to_state tool round-trip.
    assert llm.call_order == ["research", "strategist", "strategist", "generator", "review"]
    # Research URL reached strategist prompt, and brief reached generator prompt.
    assert "https://example.org/bakery-trends" in llm.seen_prompts["strategist"][0]
    assert "Warm Whole-Grain Morning" in llm.seen_prompts["generator"][0]
    # Unrequested 'x' channel was filtered out.
    assert [d.channel for d in result.generated_content.drafts] == ["linkedin"]
    assert any("unrequested channel" in w.lower() for w in result.warnings)
    assert result.sources == ["https://example.org/bakery-trends"]
    assert result.quality_review.status == "pass"

    formatted = format_campaign_result(result)
    assert "DRAFTS - HUMAN APPROVAL REQUIRED" in formatted
    assert "https://example.org/bakery-trends" in formatted

    markdown = format_campaign_markdown(result)
    assert "# Omni-Channel Marketing Campaign Report:" in markdown
    assert "https://example.org/bakery-trends" in markdown


def test_search_tool_exception_is_handled_gracefully():
    """Verify ToolErrorMiddleware catches search tool exceptions without crashing."""

    @tool("mock_search")
    def mock_search(query: str) -> str:
        """Mock search tool that raises a simulated network error."""
        raise RuntimeError(f"Simulated search outage for {query}")

    llm = ScriptedMarketingChatModel(
        invoke_search_tool=True,
        responses={
            "research": [
                {
                    "status": "error",
                    "topic": "Eco coffee cup",
                    "summary": "Search tool failed; no market evidence retrieved.",
                    "findings": [],
                    "limitations": ["Tavily Search tool raised an exception."],
                    "accessed_at": "2026-12-03T17:00:00Z",
                }
            ],
            "strategist": [_sample_brief(channels=["linkedin"])],
            "generator": [_sample_generated(channels=["linkedin"])],
        },
    )

    result = run_campaign_sync(
        "Promote eco coffee cup on LinkedIn",
        model=llm,
        search_tool=mock_search,
        include_reviewer=False,
    )

    assert result.status == "partial"
    assert any("mock_search" in w for w in result.warnings)
    assert result.research_report is not None
    assert result.research_report.status == "error"


def test_strategist_malformed_json_prevents_ungrounded_generation():
    """Verify malformed strategist output stops brief saving and warns on generation."""
    llm = ScriptedMarketingChatModel(
        responses={
            "research": [_sample_research()],
            "strategist": ["Not valid JSON at all!"],
            "generator": [_sample_generated(channels=["linkedin"])],
        }
    )

    result = run_campaign_sync(
        "Promote eco coffee cup on LinkedIn",
        model=llm,
        include_reviewer=False,
    )

    assert result.status == "partial"
    assert result.research_report is not None
    assert result.strategy_brief is None
    assert result.generated_content is None
    assert any("Strategy brief validation failed" in w for w in result.warnings)
    assert any("strategy_brief is missing" in w for w in result.warnings)


def test_review_requests_revision_and_succeeds():
    """Verify LangGraph bounded revision loop sends feedback back to generator and passes on retry."""
    llm = ScriptedMarketingChatModel(
        responses={
            "research": [_sample_research()],
            "strategist": [_sample_brief(channels=["linkedin"])],
            "generator": [
                _sample_generated(channels=["linkedin"]),
                {
                    "campaign_name": "Warm Whole-Grain Morning",
                    "drafts": [
                        {
                            "channel": "linkedin",
                            "title_or_subject": "Revised Whole-Grain Loaf Post",
                            "body": "Revised copy addressing tone and clear CTA.",
                            "call_to_action": "Visit us Saturday at 8 AM.",
                            "hashtags": ["#Bakery"],
                            "notes": ["Revised after review"],
                        }
                    ],
                    "status": "draft",
                },
            ],
            "review": [
                {
                    "status": "revise",
                    "issues": ["Make CTA more specific"],
                    "revision_instructions": ["Specify Saturday morning opening time"],
                    "factual_claims_to_verify": [],
                    "policy_or_compliance_flags": [],
                },
                {
                    "status": "pass",
                    "issues": [],
                    "revision_instructions": [],
                    "factual_claims_to_verify": [],
                    "policy_or_compliance_flags": [],
                },
            ],
        }
    )

    result = run_campaign_sync(
        "Promote whole-grain loaf on LinkedIn",
        model=llm,
        include_reviewer=True,
        max_revisions=2,
    )

    assert result.status == "completed"
    assert len(result.review_history) == 2
    assert [r.status for r in result.review_history] == ["revise", "pass"]
    assert result.quality_review.status == "pass"
    assert "Revised Whole-Grain Loaf Post" in result.generated_content.drafts[0].title_or_subject
    assert "Specify Saturday morning opening time" in llm.seen_prompts["generator"][1]


def test_review_revision_limit_escalates_to_human_review():
    """Verify endless revision loops are prevented by max_revisions cap in LangGraph routing."""
    always_revise = {
        "status": "revise",
        "issues": ["Still needs verification"],
        "revision_instructions": ["Tone adjustment needed"],
        "factual_claims_to_verify": ["Verify grain origin"],
        "policy_or_compliance_flags": [],
    }
    llm = ScriptedMarketingChatModel(
        responses={
            "research": [_sample_research()],
            "strategist": [_sample_brief(channels=["linkedin"])],
            "generator": [_sample_generated(channels=["linkedin"])],
            "review": [always_revise, always_revise],
        }
    )

    result = run_campaign_sync(
        "Promote whole-grain loaf on LinkedIn",
        model=llm,
        include_reviewer=True,
        max_revisions=1,
    )

    assert result.status == "completed"
    assert len(result.review_history) == 2
    assert result.quality_review.status == "human_review"
    assert any("Revision limit (1) reached" in w for w in result.warnings)


def test_empty_research_and_no_urls_emit_warnings_end_to_end():
    """Verify empty research findings mark insufficient_evidence and propagate warnings."""
    empty_research = {
        "status": "success",
        "topic": "Niche product",
        "summary": "No relevant web results found.",
        "findings": [],
        "limitations": ["Zero search hits"],
        "accessed_at": "2026-12-03T17:00:00Z",
    }
    llm = ScriptedMarketingChatModel(
        responses={
            "research": [empty_research],
            "strategist": [_sample_brief(channels=["linkedin"])],
            "generator": [_sample_generated(channels=["linkedin"])],
        }
    )

    result = run_campaign_sync(
        "Promote niche B2B widget on LinkedIn",
        model=llm,
        include_reviewer=False,
    )

    assert result.status == "completed"
    assert result.research_report.status == "insufficient_evidence"
    assert result.sources == []
    assert any("no findings" in w.lower() for w in result.warnings)


def test_model_exception_is_caught_and_redacts_secrets(monkeypatch):
    """Verify model errors do not crash the pipeline and never expose API keys."""
    fake_google_key = "AIzaSyFakeKeyThatMustNotLeak123456"
    fake_tavily_key = "tvly-FakeTavilyKeyThatMustNotLeak987654"
    monkeypatch.setenv("GOOGLE_API_KEY", fake_google_key)
    monkeypatch.setenv("TAVILY_API_KEY", fake_tavily_key)

    class FailingChatModel(BaseChatModel):
        model: str = "gemini-3.5-flash-lite"

        @property
        def _llm_type(self) -> str:
            return "failing-chat-model"

        def bind_tools(self, tools, *, tool_choice=None, **kwargs):
            del tools, tool_choice, kwargs
            return self

        def _generate(
            self,
            messages: list[BaseMessage],
            stop: list[str] | None = None,
            run_manager: Any = None,
            **kwargs: Any,
        ) -> ChatResult:
            del messages, stop, run_manager, kwargs
            raise RuntimeError(
                f"Upstream failure for google={fake_google_key} tavily={fake_tavily_key}"
            )

    result = run_campaign_sync(
        "Promote eco coffee cup on LinkedIn",
        model=FailingChatModel(),
        include_reviewer=False,
    )

    assert result.status == "error"
    assert result.error is not None
    assert fake_google_key not in result.error
    assert fake_tavily_key not in result.error
    assert "[REDACTED]" in result.error


@pytest.mark.integration
def test_live_langchain_campaign_smoke():
    """Optional live integration test (excluded from default CI; requires GOOGLE_API_KEY)."""
    result = run_campaign_sync(
        "Promote our seasonal whole-grain bakery loaf on LinkedIn",
        include_reviewer=True,
    )
    assert result.status in {"completed", "partial"}
