"""Deterministic end-to-end ADK Runner orchestration tests with mocked LLM/search."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

import pytest
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools import FunctionTool
from google.genai import types
from pydantic import Field

from src.workflow import format_campaign_result, run_campaign_sync


class ScriptedMarketingLlm(BaseLlm):
    """Deterministic fake BaseLlm that records calls and returns scripted responses."""

    model: str = "gemini-2.5-flash"
    responses: dict[str, list[dict[str, Any] | str]] = Field(default_factory=dict)
    call_order: list[str] = Field(default_factory=list)
    seen_instructions: dict[str, list[str]] = Field(default_factory=dict)
    invoke_search_tool: bool = False
    invoke_save_brief_tool: bool = False

    def _detect_stage(self, system_instruction: str) -> str:
        if "Market Research Agent" in system_instruction:
            return "research"
        if "Content Strategist Agent" in system_instruction:
            return "strategist"
        if "Content Generator Agent" in system_instruction:
            return "generator"
        if "Quality Review Agent" in system_instruction:
            return "review"
        return "unknown"

    @staticmethod
    def _instruction_to_text(llm_request: LlmRequest) -> str:
        if not llm_request.config or not llm_request.config.system_instruction:
            return ""
        si = llm_request.config.system_instruction
        if isinstance(si, str):
            return si
        if isinstance(si, types.Content) and si.parts:
            return "\n".join(p.text or "" for p in si.parts)
        return str(si)

    @staticmethod
    def _has_tool_response(llm_request: LlmRequest) -> bool:
        for content in llm_request.contents or []:
            for part in content.parts or []:
                if getattr(part, "function_response", None) is not None:
                    return True
        return False

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        del stream
        instruction_text = self._instruction_to_text(llm_request)
        stage = self._detect_stage(instruction_text)
        self.call_order.append(stage)
        self.seen_instructions.setdefault(stage, []).append(instruction_text)

        has_tool_reply = self._has_tool_response(llm_request)

        if stage == "research" and self.invoke_search_tool and not has_tool_reply:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_function_call(
                            name="mock_search",
                            args={"query": "whole-grain bakery trends"},
                        )
                    ],
                )
            )
            return

        queue = self.responses.get(stage, [])
        payload = queue.pop(0) if len(queue) > 1 else (queue[0] if queue else "{}")
        payload_text = payload if isinstance(payload, str) else json.dumps(payload)

        if stage == "strategist" and self.invoke_save_brief_tool and not has_tool_reply:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_function_call(
                            name="save_content_brief_to_state",
                            args={"brief_json": payload_text},
                        )
                    ],
                )
            )
            return

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=payload_text)],
            )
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


def test_full_sequential_handoff_and_channel_filtering():
    """Verify research -> strategist -> generator -> review order and state handoff."""
    llm = ScriptedMarketingLlm(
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
    # Strategist called twice due to SaveBriefTool round-trip.
    assert llm.call_order == ["research", "strategist", "strategist", "generator", "review"]
    # Research URL reached strategist prompt, and brief reached generator prompt.
    assert "https://example.org/bakery-trends" in llm.seen_instructions["strategist"][0]
    assert "Warm Whole-Grain Morning" in llm.seen_instructions["generator"][0]
    # Unrequested 'x' channel was filtered out.
    assert [d.channel for d in result.generated_content.drafts] == ["linkedin"]
    assert any("unrequested channel" in w.lower() for w in result.warnings)
    assert result.sources == ["https://example.org/bakery-trends"]
    assert result.quality_review.status == "pass"

    formatted = format_campaign_result(result)
    assert "DRAFTS - HUMAN APPROVAL REQUIRED" in formatted
    assert "https://example.org/bakery-trends" in formatted


def test_search_tool_exception_is_handled_gracefully():
    """Verify tool error callback catches search tool exceptions without crashing."""

    def mock_search(query: str) -> str:
        """Mock search tool that raises a simulated network error."""
        raise RuntimeError(f"Simulated search outage for {query}")

    llm = ScriptedMarketingLlm(
        invoke_search_tool=True,
        responses={
            "research": [
                {
                    "status": "error",
                    "topic": "Eco coffee cup",
                    "summary": "Search tool failed; no market evidence retrieved.",
                    "findings": [],
                    "limitations": ["Google Search tool raised an exception."],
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
        search_tool=FunctionTool(mock_search),
        include_reviewer=False,
    )

    assert result.status == "partial"
    assert any("Tool 'mock_search' failed" in w for w in result.warnings)
    assert result.research_report is not None
    assert result.research_report.status == "error"


def test_strategist_malformed_json_prevents_ungrounded_generation():
    """Verify malformed strategist output stops brief saving and warns on generation."""
    llm = ScriptedMarketingLlm(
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
    """Verify bounded review loop sends feedback back to generator and passes on retry."""
    llm = ScriptedMarketingLlm(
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
    assert "Specify Saturday morning opening time" in llm.seen_instructions["generator"][1]


def test_review_revision_limit_escalates_to_human_review():
    """Verify endless revision loops are prevented by max_revisions cap."""
    always_revise = {
        "status": "revise",
        "issues": ["Still needs verification"],
        "revision_instructions": ["Tone adjustment needed"],
        "factual_claims_to_verify": ["Verify grain origin"],
        "policy_or_compliance_flags": [],
    }
    llm = ScriptedMarketingLlm(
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
    llm = ScriptedMarketingLlm(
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
    fake_key = "AIzaSyFakeKeyThatMustNotLeak123456"
    monkeypatch.setenv("GOOGLE_API_KEY", fake_key)

    class FailingLlm(BaseLlm):
        model: str = "gemini-2.5-flash"

        async def generate_content_async(
            self, llm_request: LlmRequest, stream: bool = False
        ) -> AsyncGenerator[LlmResponse, None]:
            del llm_request, stream
            raise RuntimeError(f"Upstream failure for key {fake_key}")
            yield  # pragma: no cover

    result = run_campaign_sync(
        "Promote eco coffee cup on LinkedIn",
        model=FailingLlm(),
        include_reviewer=False,
    )

    assert result.status == "error"
    assert result.error is not None
    assert fake_key not in result.error
    assert "[REDACTED]" in result.error


@pytest.mark.integration
def test_live_google_adk_campaign_smoke():
    """Optional live integration test (excluded from default CI; requires GOOGLE_API_KEY)."""
    result = run_campaign_sync(
        "Promote our seasonal whole-grain bakery loaf on LinkedIn",
        include_reviewer=True,
    )
    assert result.status in {"completed", "partial"}
