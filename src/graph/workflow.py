"""LangGraph orchestration, explicit shared state, bounded review loop, and formatting."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from src.agents import (
    build_generator_prompt,
    build_research_prompt,
    build_reviewer_prompt,
    build_strategist_prompt,
    create_chat_model,
    create_content_generator_agent,
    create_content_strategist_agent,
    create_market_research_agent,
    create_quality_reviewer_agent,
    extract_agent_response_text,
    inspect_tool_messages,
    make_user_message,
)
from src.config.settings import (
    MAX_REVIEW_REVISIONS,
    configure_logging,
    get_settings,
    redact_secrets,
)
from src.graph.state import CampaignGraphState
from src.schemas.campaign import (
    CampaignRequest,
    CampaignResult,
    GeneratedContent,
    ResearchReport,
    ReviewResult,
    StrategyBrief,
    parse_campaign_request,
)
from src.validation import (
    OutputParseError,
    parse_generated_content,
    parse_research_report,
    parse_review_result,
    parse_strategy_brief,
)

logger = configure_logging()


def _merge_warnings(existing: list[str] | None, new_items: list[str]) -> list[str]:
    merged = list(existing or [])
    for item in new_items:
        if item and item not in merged:
            merged.append(item)
    return merged


def _collect_sources(research_report: ResearchReport | None) -> list[str]:
    if research_report is None:
        return []
    sources: list[str] = []
    for finding in research_report.findings:
        for url in finding.source_urls:
            if url not in sources:
                sources.append(url)
    return sources


def build_campaign_graph(
    model: str | BaseChatModel | None = None,
    search_tool: BaseTool | Any | None = None,
    *,
    api_key: str | None = None,
    timeout_seconds: float | None = None,
    allow_deferred: bool = True,
) -> Any:
    """Build and compile the LangGraph StateGraph orchestrating all four LangChain agents."""
    resolved_model: str | BaseChatModel | None = model
    if isinstance(resolved_model, str) or resolved_model is None:
        resolved_model = create_chat_model(
            resolved_model,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            allow_deferred=allow_deferred,
        )

    research_agent = create_market_research_agent(
        model=resolved_model,
        search_tool=search_tool,
        allow_deferred=allow_deferred,
    )
    strategist_agent = create_content_strategist_agent(
        model=resolved_model,
        allow_deferred=allow_deferred,
    )
    generator_agent = create_content_generator_agent(
        model=resolved_model,
        allow_deferred=allow_deferred,
    )
    reviewer_agent = create_quality_reviewer_agent(
        model=resolved_model,
        allow_deferred=allow_deferred,
    )

    async def market_research_node(state: CampaignGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        warnings = list(state.get("warnings") or [])
        tool_errors = list(state.get("tool_errors") or [])
        timings = dict(state.get("timings_ms") or {})
        campaign_req = dict(state.get("campaign_request") or {})
        topic = str(campaign_req.get("product_or_service") or "Campaign Research")

        try:
            prompt = build_research_prompt(campaign_req)
            output = await research_agent.ainvoke({"messages": make_user_message(prompt)})
            t_errs, t_warns, _ = inspect_tool_messages(output)
            tool_errors.extend(t_errs)
            warnings = _merge_warnings(warnings, t_warns)

            raw_text = extract_agent_response_text(output)
            report, parse_warnings = parse_research_report(raw_text, fallback_topic=topic)
            warnings = _merge_warnings(warnings, parse_warnings)
            logger.info(
                "Market research completed (status=%s, findings=%d).",
                report.status,
                len(report.findings),
            )
            return {
                "research_report": report.model_dump(),
                "research_error": None,
                "warnings": warnings,
                "tool_errors": tool_errors,
                "timings_ms": {
                    **timings,
                    "market_research_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except OutputParseError as exc:
            msg = f"Market research output validation failed: {redact_secrets(str(exc))}"
            logger.warning(msg)
            return {
                "research_report": None,
                "research_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "tool_errors": tool_errors,
                "timings_ms": {
                    **timings,
                    "market_research_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except Exception as exc:
            msg = f"Market research execution failed: {redact_secrets(str(exc))}"
            logger.error(msg)
            return {
                "research_report": None,
                "research_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "tool_errors": tool_errors,
                "timings_ms": {
                    **timings,
                    "market_research_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }

    async def content_strategist_node(state: CampaignGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        warnings = list(state.get("warnings") or [])
        tool_errors = list(state.get("tool_errors") or [])
        timings = dict(state.get("timings_ms") or {})
        campaign_req = dict(state.get("campaign_request") or {})
        requested_channels = list(state.get("requested_channels") or ["linkedin", "x"])

        try:
            prompt = build_strategist_prompt(
                campaign_req,
                state.get("research_report"),
                requested_channels,
            )
            output = await strategist_agent.ainvoke({"messages": make_user_message(prompt)})
            t_errs, t_warns, saved_brief = inspect_tool_messages(output)
            tool_errors.extend(t_errs)
            warnings = _merge_warnings(warnings, t_warns)

            raw_text = extract_agent_response_text(output)
            candidate = raw_text if raw_text.strip() else saved_brief
            try:
                brief, parse_warnings = parse_strategy_brief(
                    candidate, requested_channels=requested_channels
                )
            except OutputParseError:
                if saved_brief is not None:
                    brief, parse_warnings = parse_strategy_brief(
                        saved_brief, requested_channels=requested_channels
                    )
                else:
                    raise

            warnings = _merge_warnings(warnings, parse_warnings)
            logger.info(
                "Strategy brief validated (campaign='%s', channels=%s).",
                brief.campaign_name,
                brief.channels,
            )
            return {
                "strategy_brief": brief.model_dump(),
                "strategy_error": None,
                "warnings": warnings,
                "tool_errors": tool_errors,
                "timings_ms": {
                    **timings,
                    "content_strategist_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except OutputParseError as exc:
            msg = f"Strategy brief validation failed: {redact_secrets(str(exc))}"
            logger.warning(msg)
            return {
                "strategy_brief": None,
                "strategy_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "tool_errors": tool_errors,
                "timings_ms": {
                    **timings,
                    "content_strategist_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except Exception as exc:
            msg = f"Content strategist execution failed: {redact_secrets(str(exc))}"
            logger.error(msg)
            return {
                "strategy_brief": None,
                "strategy_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "tool_errors": tool_errors,
                "timings_ms": {
                    **timings,
                    "content_strategist_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }

    async def content_generator_node(state: CampaignGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        warnings = list(state.get("warnings") or [])
        timings = dict(state.get("timings_ms") or {})

        if not state.get("strategy_brief"):
            msg = "Content generation skipped or ungrounded because strategy_brief is missing."
            logger.warning(msg)
            return {
                "generated_content": None,
                "generation_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "timings_ms": {
                    **timings,
                    "content_generator_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }

        campaign_req = dict(state.get("campaign_request") or {})
        requested_channels = list(state.get("requested_channels") or [])

        try:
            prompt = build_generator_prompt(
                campaign_req,
                state.get("strategy_brief"),
                requested_channels,
                quality_review=state.get("quality_review"),
            )
            output = await generator_agent.ainvoke({"messages": make_user_message(prompt)})
            raw_text = extract_agent_response_text(output)
            content, parse_warnings = parse_generated_content(
                raw_text, requested_channels=requested_channels
            )
            warnings = _merge_warnings(warnings, parse_warnings)
            logger.info(
                "Generated %d channel draft(s) for '%s'.",
                len(content.drafts),
                content.campaign_name,
            )
            return {
                "generated_content": content.model_dump(),
                "generation_error": None,
                "warnings": warnings,
                "timings_ms": {
                    **timings,
                    "content_generator_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except OutputParseError as exc:
            msg = f"Generated content validation failed: {redact_secrets(str(exc))}"
            logger.warning(msg)
            return {
                "generation_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "timings_ms": {
                    **timings,
                    "content_generator_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except Exception as exc:
            msg = f"Content generator execution failed: {redact_secrets(str(exc))}"
            logger.error(msg)
            return {
                "generation_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "timings_ms": {
                    **timings,
                    "content_generator_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }

    async def quality_reviewer_node(state: CampaignGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        warnings = list(state.get("warnings") or [])
        timings = dict(state.get("timings_ms") or {})
        history = list(state.get("review_history") or [])
        revision_count = int(state.get("revision_count") or 0)
        max_revisions = int(state.get("max_revisions") or 0)

        try:
            prompt = build_reviewer_prompt(
                dict(state.get("campaign_request") or {}),
                state.get("research_report"),
                state.get("strategy_brief"),
                state.get("generated_content"),
            )
            output = await reviewer_agent.ainvoke({"messages": make_user_message(prompt)})
            raw_text = extract_agent_response_text(output)
            review, parse_warnings = parse_review_result(raw_text)
            warnings = _merge_warnings(warnings, parse_warnings)

            if review.status == "revise" and revision_count >= max_revisions:
                limit_warning = (
                    f"Revision limit ({max_revisions}) reached; "
                    "human review is required before publication."
                )
                warnings = _merge_warnings(warnings, [limit_warning])
                review = review.model_copy(update={"status": "human_review"})

            review_dict = review.model_dump()
            history.append(review_dict)
            logger.info("Quality review completed (status=%s).", review.status)

            next_revision_count = (
                revision_count + 1 if review.status == "revise" else revision_count
            )
            return {
                "quality_review": review_dict,
                "review_history": history,
                "revision_count": next_revision_count,
                "review_error": None,
                "warnings": warnings,
                "timings_ms": {
                    **timings,
                    "quality_reviewer_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except OutputParseError as exc:
            msg = f"Quality review output validation failed: {redact_secrets(str(exc))}"
            logger.warning(msg)
            return {
                "review_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "timings_ms": {
                    **timings,
                    "quality_reviewer_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }
        except Exception as exc:
            msg = f"Quality review stage failed: {redact_secrets(str(exc))}"
            logger.warning(msg)
            return {
                "review_error": msg,
                "warnings": _merge_warnings(warnings, [msg]),
                "timings_ms": {
                    **timings,
                    "quality_reviewer_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            }

    def route_after_generator(state: CampaignGraphState) -> str:
        if state.get("include_reviewer") and state.get("generated_content") is not None:
            return "quality_reviewer"
        return END

    def route_after_reviewer(state: CampaignGraphState) -> str:
        review = state.get("quality_review") or {}
        if review.get("status") == "revise":
            return "content_generator"
        return END

    graph = StateGraph(CampaignGraphState)
    graph.add_node("market_research", market_research_node)
    graph.add_node("content_strategist", content_strategist_node)
    graph.add_node("content_generator", content_generator_node)
    graph.add_node("quality_reviewer", quality_reviewer_node)

    graph.add_edge(START, "market_research")
    graph.add_edge("market_research", "content_strategist")
    graph.add_edge("content_strategist", "content_generator")
    graph.add_conditional_edges(
        "content_generator",
        route_after_generator,
        {
            "quality_reviewer": "quality_reviewer",
            END: END,
        },
    )
    graph.add_conditional_edges(
        "quality_reviewer",
        route_after_reviewer,
        {
            "content_generator": "content_generator",
            END: END,
        },
    )

    return graph.compile()


def build_orchestrator(
    model: str | BaseChatModel | None = None,
    search_tool: BaseTool | Any | None = None,
) -> Any:
    """Backward-compatible alias returning the compiled LangGraph campaign workflow."""
    return build_campaign_graph(model=model, search_tool=search_tool)


async def run_campaign(
    campaign_input: str | dict[str, Any] | CampaignRequest,
    *,
    model: str | BaseChatModel | None = None,
    search_tool: BaseTool | Any | None = None,
    include_reviewer: bool = True,
    max_revisions: int = MAX_REVIEW_REVISIONS,
    timeout_seconds: float | None = None,
    require_api_key: bool | None = None,
    on_stage_update: Callable[[str, dict[str, Any]], None] | None = None,
) -> CampaignResult:
    """Run the LangGraph multi-agent marketing campaign workflow and return structured results."""
    needs_key = (
        not isinstance(model, BaseChatModel)
        if require_api_key is None
        else require_api_key
    )
    settings = get_settings(require_api_key=needs_key)
    resolved_timeout = timeout_seconds or settings.timeout_seconds
    resolved_model: str | BaseChatModel = model if model is not None else settings.model_name
    bounded_revisions = max(0, min(max_revisions, MAX_REVIEW_REVISIONS))

    request = parse_campaign_request(campaign_input)
    logger.info(
        "Starting LangGraph campaign workflow for '%s' (channels=%s).",
        request.product_or_service,
        request.channels,
    )

    initial_state: CampaignGraphState = {
        "campaign_request": request.model_dump(),
        "requested_channels": list(request.channels),
        "research_report": None,
        "strategy_brief": None,
        "generated_content": None,
        "quality_review": None,
        "review_history": [],
        "revision_count": 0,
        "max_revisions": bounded_revisions,
        "include_reviewer": include_reviewer,
        "warnings": list(request.assumptions),
        "tool_errors": [],
        "research_error": None,
        "strategy_error": None,
        "generation_error": None,
        "review_error": None,
        "timings_ms": {},
    }

    compiled_graph = build_campaign_graph(
        model=resolved_model,
        search_tool=search_tool,
        api_key=settings.google_api_key if needs_key else None,
        timeout_seconds=resolved_timeout,
        allow_deferred=not needs_key,
    )

    pipeline_error: str | None = None
    final_state: dict[str, Any] = dict(initial_state)
    t0 = time.perf_counter()
    try:
        # Allow enough recursion steps for bounded review cycles.
        recursion_limit = max(25, 10 + (bounded_revisions + 1) * 4)

        async def _execute_graph() -> dict[str, Any]:
            if on_stage_update is None:
                return await compiled_graph.ainvoke(
                    initial_state,
                    config={"recursion_limit": recursion_limit},
                )
            accumulated: dict[str, Any] = dict(initial_state)
            async for chunk in compiled_graph.astream(
                initial_state,
                config={"recursion_limit": recursion_limit},
                stream_mode="updates",
            ):
                if isinstance(chunk, dict):
                    for node_name, node_update in chunk.items():
                        if isinstance(node_update, dict):
                            accumulated.update(node_update)
                        on_stage_update(str(node_name), dict(accumulated))
            return accumulated

        final_state = await asyncio.wait_for(
            _execute_graph(),
            timeout=resolved_timeout,
        )
    except asyncio.TimeoutError:
        pipeline_error = f"Campaign workflow timed out after {resolved_timeout:.1f}s."
        logger.error(pipeline_error)
    except Exception as exc:
        pipeline_error = f"Workflow execution failed: {redact_secrets(str(exc))}"
        logger.error(pipeline_error)

    timings_ms = dict(final_state.get("timings_ms") or {})
    timings_ms["total_pipeline_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    research_report = (
        ResearchReport.model_validate(final_state["research_report"])
        if final_state.get("research_report")
        else None
    )
    strategy_brief = (
        StrategyBrief.model_validate(final_state["strategy_brief"])
        if final_state.get("strategy_brief")
        else None
    )
    generated_content = (
        GeneratedContent.model_validate(final_state["generated_content"])
        if final_state.get("generated_content")
        else None
    )
    quality_review = (
        ReviewResult.model_validate(final_state["quality_review"])
        if final_state.get("quality_review")
        else None
    )
    review_history = [
        ReviewResult.model_validate(item)
        for item in (final_state.get("review_history") or [])
    ]
    warnings: list[str] = list(final_state.get("warnings") or [])

    stage_errors = [
        err
        for err in (
            pipeline_error,
            final_state.get("research_error"),
            final_state.get("strategy_error"),
            final_state.get("generation_error"),
            final_state.get("review_error"),
        )
        if err
    ]

    if pipeline_error and research_report is None and strategy_brief is None:
        overall_status = "error"
    elif (
        stage_errors
        or generated_content is None
        or (research_report is not None and research_report.status == "error")
    ):
        overall_status = (
            "partial"
            if (research_report or strategy_brief or generated_content)
            else "error"
        )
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


def format_campaign_markdown(result: CampaignResult) -> str:
    """Format a CampaignResult into a clean, downloadable Markdown campaign report."""
    req = result.campaign_request
    lines: list[str] = [
        f"# Omni-Channel Marketing Campaign Report: {req.product_or_service}",
        "",
        f"- **Workflow Status:** `{result.status.upper()}`",
        f"- **Objective:** {req.objective}",
        f"- **Target Audience:** {req.target_audience}",
        f"- **Market / Region:** {req.region}",
        f"- **Brand Tone:** {req.tone}",
        f"- **Selected Channels:** {', '.join(req.channels)}",
        "",
        "> **Draft Notice:** All generated channel copy is a draft requiring human approval before publication.",
        "",
    ]

    if result.error:
        lines.extend(["## Execution Errors", "", f"- {result.error}", ""])

    if result.research_report:
        r = result.research_report
        lines.extend(
            [
                "## 1. Market Research",
                "",
                f"- **Status:** `{r.status}`",
                f"- **Topic:** {r.topic}",
                f"- **Summary:** {r.summary}",
                "",
            ]
        )
        if r.findings:
            lines.append("### Key Findings")
            lines.append("")
            for idx, finding in enumerate(r.findings, start=1):
                lines.append(
                    f"{idx}. **[{finding.type} | {finding.confidence}]** {finding.finding}"
                )
                if finding.evidence:
                    lines.append(f"   - Evidence: {finding.evidence}")
                if finding.source_urls:
                    lines.append(f"   - Sources: {', '.join(finding.source_urls)}")
            lines.append("")
        if r.limitations:
            lines.extend(["### Research Limitations", "", *[f"- {lim}" for lim in r.limitations], ""])

    lines.extend(
        [
            "## 2. Audience Analysis",
            "",
            f"- **Requested Audience:** {req.target_audience}",
        ]
    )
    if result.strategy_brief:
        lines.append(f"- **Strategist Audience Definition:** {result.strategy_brief.target_audience}")
    if result.research_report:
        audience_findings = [
            f for f in result.research_report.findings if f.type == "audience_need"
        ]
        for f in audience_findings:
            lines.append(f"- **Audience Need ({f.confidence}):** {f.finding}")
    lines.append("")

    if result.strategy_brief:
        b = result.strategy_brief
        lines.extend(
            [
                "## 3. Marketing Strategy & Campaign Plan",
                "",
                f"- **Campaign Name:** {b.campaign_name}",
                f"- **Objective:** {b.objective}",
                f"- **Positioning:** {b.positioning}",
                f"- **Key Message:** {b.key_message}",
                f"- **Tone:** {b.tone}",
                f"- **Call to Action:** {b.call_to_action}",
                f"- **Keywords:** {', '.join(b.keywords) if b.keywords else 'None'}",
                "",
            ]
        )
        if b.supporting_points:
            lines.extend(["### Supporting Points", "", *[f"- {pt}" for pt in b.supporting_points], ""])
        if b.success_metrics:
            lines.extend(["### Success Metrics", "", *[f"- {m}" for m in b.success_metrics], ""])
        if b.content_plan:
            lines.extend(
                [
                    "### Campaign Content Plan",
                    "",
                    "| Day / Date | Channel | Topic | Purpose |",
                    "| --- | --- | --- | --- |",
                    *[
                        f"| {item.day_or_date} | {item.channel} | {item.topic} | {item.purpose} |"
                        for item in b.content_plan
                    ],
                    "",
                ]
            )
        if b.claims_to_verify:
            lines.extend(["### Claims to Verify", "", *[f"- {c}" for c in b.claims_to_verify], ""])

    selected_channels = set(req.channels)
    if result.generated_content and result.generated_content.drafts:
        lines.extend(["## 4. Channel Content Drafts", ""])
        for draft in result.generated_content.drafts:
            if draft.channel not in selected_channels:
                continue
            lines.extend(
                [
                    f"### {draft.channel.upper()} — {draft.title_or_subject or 'Draft'}",
                    "",
                    draft.body,
                    "",
                    f"**Call to Action:** {draft.call_to_action}",
                ]
            )
            if draft.hashtags:
                lines.append(f"**Hashtags:** {' '.join(draft.hashtags)}")
            if draft.notes:
                lines.append(f"**Notes:** {'; '.join(draft.notes)}")
            lines.append("")

    if result.quality_review:
        q = result.quality_review
        lines.extend(
            [
                "## 5. Quality Review & Improvement Suggestions",
                "",
                f"- **Review Status:** `{q.status}`",
                f"- **Review Passes Completed:** {len(result.review_history) or 1}",
                "",
            ]
        )
        if q.issues:
            lines.extend(["### Issues Identified", "", *[f"- {i}" for i in q.issues], ""])
        if q.revision_instructions:
            lines.extend(
                [
                    "### Improvement Suggestions",
                    "",
                    *[f"- {r}" for r in q.revision_instructions],
                    "",
                ]
            )
        if q.factual_claims_to_verify:
            lines.extend(
                [
                    "### Factual Claims to Verify",
                    "",
                    *[f"- {c}" for c in q.factual_claims_to_verify],
                    "",
                ]
            )
        if q.policy_or_compliance_flags:
            lines.extend(
                [
                    "### Policy / Compliance Flags",
                    "",
                    *[f"- {p}" for p in q.policy_or_compliance_flags],
                    "",
                ]
            )

    if result.sources:
        lines.extend(["## 6. Sources", "", *[f"- {url}" for url in result.sources], ""])

    if result.warnings:
        lines.extend(["## Assumptions & Warnings", "", *[f"- {w}" for w in result.warnings], ""])

    if result.timings_ms:
        lines.extend(
            [
                "## Execution Timings",
                "",
                *[f"- `{k}`: {v} ms" for k, v in result.timings_ms.items()],
                "",
            ]
        )

    return "\n".join(lines).strip() + "\n"
