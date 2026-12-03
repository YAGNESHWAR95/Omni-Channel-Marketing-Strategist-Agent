"""Workflow orchestration, ADK Runner execution, bounded review loop, and formatting."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from google.adk.agents import SequentialAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from src.agents import create_agents, create_review_agent
from src.config import (
    MAX_REVIEW_REVISIONS,
    configure_logging,
    get_settings,
    redact_secrets,
)
from src.schemas import (
    CampaignRequest,
    CampaignResult,
    GeneratedContent,
    ResearchReport,
    ReviewResult,
    StrategyBrief,
    parse_campaign_request,
)

APP_NAME = "omni_channel_marketing_strategist"
DEFAULT_USER_ID = "campaign_owner"

logger = configure_logging()


def build_orchestrator(
    model: str | BaseLlm | None = None,
    search_tool: Any = None,
) -> SequentialAgent:
    """Construct and return the core 3-agent SequentialAgent orchestrator."""
    research_agent, strategist_agent, generator_agent = create_agents(
        model=model,
        search_tool=search_tool,
    )

    return SequentialAgent(
        name="OmniChannel_Strategist_Orchestrator",
        description="Manages the end-to-end process: research, strategy, and content drafting.",
        sub_agents=[
            research_agent,
            strategist_agent,
            generator_agent,
        ],
    )


async def _drain_runner(
    runner: Runner,
    *,
    user_id: str,
    session_id: str,
    message_text: str,
    timeout_seconds: float,
) -> None:
    """Execute an ADK Runner until completion with timeout protection."""
    content = types.Content(
        role="user",
        parts=[types.Part.from_text(text=message_text)],
    )

    async def _consume() -> None:
        async for _event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            pass

    await asyncio.wait_for(_consume(), timeout=timeout_seconds)


def _collect_sources(research_report: ResearchReport | None) -> list[str]:
    if research_report is None:
        return []
    sources: list[str] = []
    for finding in research_report.findings:
        for url in finding.source_urls:
            if url not in sources:
                sources.append(url)
    return sources


async def run_campaign(
    campaign_input: str | dict[str, Any] | CampaignRequest,
    *,
    model: str | BaseLlm | None = None,
    search_tool: Any = None,
    include_reviewer: bool = True,
    max_revisions: int = MAX_REVIEW_REVISIONS,
    timeout_seconds: float | None = None,
    require_api_key: bool | None = None,
) -> CampaignResult:
    """Run the full multi-agent marketing campaign workflow and return structured results."""
    # Require GOOGLE_API_KEY when using a live model string; allow mock BaseLlm in tests.
    needs_key = not isinstance(model, BaseLlm) if require_api_key is None else require_api_key
    settings = get_settings(require_api_key=needs_key)
    resolved_timeout = timeout_seconds or settings.timeout_seconds
    resolved_model: str | BaseLlm = model if model is not None else settings.model_name
    bounded_revisions = max(0, min(max_revisions, MAX_REVIEW_REVISIONS))

    request = parse_campaign_request(campaign_input)
    logger.info(
        "Starting campaign workflow for '%s' (channels=%s).",
        request.product_or_service,
        request.channels,
    )

    session_service = InMemorySessionService()
    session_id = f"session_{uuid.uuid4().hex[:12]}"
    initial_state: dict[str, Any] = {
        "campaign_request": request.model_dump(),
        "requested_channels": list(request.channels),
        "warnings": list(request.assumptions),
        "tool_errors": [],
    }
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=DEFAULT_USER_ID,
        session_id=session_id,
        state=initial_state,
    )

    timings_ms: dict[str, float] = {}
    orchestrator = build_orchestrator(model=resolved_model, search_tool=search_tool)
    core_runner = Runner(
        app_name=APP_NAME,
        agent=orchestrator,
        session_service=session_service,
    )

    pipeline_error: str | None = None
    t0 = time.perf_counter()
    try:
        await _drain_runner(
            core_runner,
            user_id=DEFAULT_USER_ID,
            session_id=session_id,
            message_text=f"Execute omni-channel campaign workflow for: {request.raw_request or request.product_or_service}",
            timeout_seconds=resolved_timeout,
        )
    except asyncio.TimeoutError:
        pipeline_error = (
            f"Campaign workflow timed out after {resolved_timeout:.1f}s."
        )
        logger.error(pipeline_error)
    except Exception as exc:
        pipeline_error = f"Workflow execution failed: {redact_secrets(str(exc))}"
        logger.error(pipeline_error)
    finally:
        timings_ms["core_pipeline_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    session = await session_service.get_session(
        app_name=APP_NAME,
        user_id=DEFAULT_USER_ID,
        session_id=session_id,
    )
    state = dict(session.state) if session else dict(initial_state)

    research_report = (
        ResearchReport.model_validate(state["research_report"])
        if state.get("research_report")
        else None
    )
    strategy_brief = (
        StrategyBrief.model_validate(state["strategy_brief"])
        if state.get("strategy_brief")
        else None
    )
    generated_content = (
        GeneratedContent.model_validate(state["generated_content"])
        if state.get("generated_content")
        else None
    )

    review_history: list[ReviewResult] = []
    quality_review: ReviewResult | None = None
    warnings: list[str] = list(state.get("warnings") or [])

    if include_reviewer and generated_content is not None and pipeline_error is None:
        review_t0 = time.perf_counter()
        try:
            for attempt in range(bounded_revisions + 1):
                review_agent = create_review_agent(model=resolved_model)
                review_runner = Runner(
                    app_name=APP_NAME,
                    agent=review_agent,
                    session_service=session_service,
                )
                await _drain_runner(
                    review_runner,
                    user_id=DEFAULT_USER_ID,
                    session_id=session_id,
                    message_text="Review generated campaign drafts against brief and research.",
                    timeout_seconds=resolved_timeout,
                )
                session = await session_service.get_session(
                    app_name=APP_NAME,
                    user_id=DEFAULT_USER_ID,
                    session_id=session_id,
                )
                state = dict(session.state) if session else state
                warnings = list(state.get("warnings") or warnings)

                if not state.get("quality_review"):
                    break

                current_review = ReviewResult.model_validate(state["quality_review"])
                review_history.append(current_review)
                quality_review = current_review

                if current_review.status != "revise":
                    break

                if attempt >= bounded_revisions:
                    limit_warning = (
                        f"Revision limit ({bounded_revisions}) reached; "
                        "human review is required before publication."
                    )
                    if limit_warning not in warnings:
                        warnings.append(limit_warning)
                    quality_review = current_review.model_copy(
                        update={"status": "human_review"}
                    )
                    review_history[-1] = quality_review
                    break

                # Revise drafts using a fresh Content_Generator_Agent reading quality_review from state.
                _, _, revision_generator = create_agents(
                    model=resolved_model,
                    search_tool=search_tool,
                )
                gen_runner = Runner(
                    app_name=APP_NAME,
                    agent=revision_generator,
                    session_service=session_service,
                )
                await _drain_runner(
                    gen_runner,
                    user_id=DEFAULT_USER_ID,
                    session_id=session_id,
                    message_text="Revise channel drafts to address quality review feedback.",
                    timeout_seconds=resolved_timeout,
                )
                session = await session_service.get_session(
                    app_name=APP_NAME,
                    user_id=DEFAULT_USER_ID,
                    session_id=session_id,
                )
                state = dict(session.state) if session else state
                warnings = list(state.get("warnings") or warnings)
                if state.get("generated_content"):
                    generated_content = GeneratedContent.model_validate(
                        state["generated_content"]
                    )
        except asyncio.TimeoutError:
            msg = f"Quality review stage timed out after {resolved_timeout:.1f}s."
            warnings.append(msg)
            logger.warning(msg)
        except Exception as exc:
            msg = f"Quality review stage failed: {redact_secrets(str(exc))}"
            warnings.append(msg)
            logger.warning(msg)
        finally:
            timings_ms["review_loop_ms"] = round((time.perf_counter() - review_t0) * 1000, 2)

    stage_errors = [
        err
        for err in (
            pipeline_error,
            state.get("research_error"),
            state.get("strategy_error"),
            state.get("generation_error"),
            state.get("review_error"),
        )
        if err
    ]

    if pipeline_error and research_report is None and strategy_brief is None:
        overall_status = "error"
    elif stage_errors or generated_content is None or (
        research_report is not None and research_report.status == "error"
    ):
        overall_status = "partial" if (research_report or strategy_brief or generated_content) else "error"
    else:
        overall_status = "completed"

    error_summary = "; ".join(stage_errors) if stage_errors else None
    sources = _collect_sources(research_report)

    return CampaignResult(
        status=overall_status,
        campaign_request=request,
        research_report=research_report,
        strategy_brief=strategy_brief,
        generated_content=generated_content,
        quality_review=quality_review,
        review_history=review_history,
        warnings=warnings,
        sources=sources,
        timings_ms=timings_ms,
        error=error_summary,
    )


def run_campaign_sync(
    campaign_input: str | dict[str, Any] | CampaignRequest,
    **kwargs: Any,
) -> CampaignResult:
    """Synchronous entry point wrapping run_campaign."""
    return asyncio.run(run_campaign(campaign_input, **kwargs))


def format_campaign_result(result: CampaignResult) -> str:
    """Format a CampaignResult into a readable CLI report with drafts clearly labeled."""
    lines: list[str] = [
        f"Status: {result.status.upper()}",
        f"Requested Channels: {', '.join(result.campaign_request.channels)}",
    ]

    if result.error:
        lines.append(f"Errors: {result.error}")

    if result.research_report:
        lines.extend(
            [
                "",
                "--- MARKET RESEARCH REPORT ---",
                f"Topic: {result.research_report.topic} (status: {result.research_report.status})",
                f"Summary: {result.research_report.summary}",
            ]
        )
        for idx, finding in enumerate(result.research_report.findings, start=1):
            urls = ", ".join(finding.source_urls) if finding.source_urls else "No URL cited"
            lines.append(
                f"  {idx}. [{finding.type} | {finding.confidence}] {finding.finding} (Sources: {urls})"
            )

    if result.strategy_brief:
        lines.extend(
            [
                "",
                "--- STRATEGY BRIEF ---",
                f"Campaign: {result.strategy_brief.campaign_name}",
                f"Objective: {result.strategy_brief.objective}",
                f"Audience: {result.strategy_brief.target_audience}",
                f"Key Message: {result.strategy_brief.key_message}",
                f"CTA: {result.strategy_brief.call_to_action}",
                f"Keywords: {', '.join(result.strategy_brief.keywords)}",
            ]
        )

    if result.generated_content:
        lines.extend(
            [
                "",
                "--- GENERATED CONTENT (DRAFTS - HUMAN APPROVAL REQUIRED) ---",
            ]
        )
        for draft in result.generated_content.drafts:
            lines.extend(
                [
                    f"\n[{draft.channel.upper()} DRAFT]",
                    f"Title/Subject: {draft.title_or_subject}",
                    draft.body,
                    f"CTA: {draft.call_to_action}",
                ]
            )
            if draft.hashtags:
                lines.append(f"Hashtags: {' '.join(draft.hashtags)}")

    if result.quality_review:
        lines.extend(
            [
                "",
                "--- QUALITY REVIEW ---",
                f"Review Status: {result.quality_review.status}",
            ]
        )
        if result.quality_review.issues:
            lines.append("Issues: " + "; ".join(result.quality_review.issues))
        if result.quality_review.factual_claims_to_verify:
            lines.append(
                "Claims to Verify: "
                + "; ".join(result.quality_review.factual_claims_to_verify)
            )

    if result.sources:
        lines.extend(["", "--- SOURCES ---", *[f"- {url}" for url in result.sources]])

    if result.warnings:
        lines.extend(
            ["", "--- ASSUMPTIONS & WARNINGS ---", *[f"- {w}" for w in result.warnings]]
        )

    if result.timings_ms:
        timing_str = ", ".join(f"{k}={v}ms" for k, v in result.timings_ms.items())
        lines.append(f"\nTimings: {timing_str}")

    return "\n".join(lines)
