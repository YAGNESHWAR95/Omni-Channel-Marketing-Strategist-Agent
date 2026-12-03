"""Streamlit web dashboard for the Omni-Channel Marketing Strategist Agent."""

from __future__ import annotations

from typing import Any

import streamlit as st

import src.graph.workflow as workflow
from src.agents import DemoShowcaseChatModel
from src.config.settings import (
    DEFAULT_MODEL_NAME,
    MAX_REVIEW_REVISIONS,
    ConfigurationError,
    get_api_key,
    get_tavily_api_key,
    redact_secrets,
)
from src.schemas.campaign import (
    SUPPORTED_CHANNELS,
    CampaignRequest,
    CampaignResult,
    CampaignValidationError,
    parse_campaign_request,
)

CHANNEL_LABELS: dict[str, str] = {
    "linkedin": "LinkedIn",
    "x": "X (Twitter)",
    "blog": "Blog",
    "email": "Email",
}

CHANNEL_SECTION_TITLES: dict[str, str] = {
    "linkedin": "LinkedIn Content",
    "x": "X Content",
    "blog": "Blog Content",
    "email": "Email Drafts",
}

STAGE_ORDER: tuple[tuple[str, str, float], ...] = (
    ("market_research", "1. Market Research Agent (Tavily Search)", 0.25),
    ("content_strategist", "2. Content Strategist Agent (Brief & Plan)", 0.50),
    ("content_generator", "3. Content Generator Agent (Channel Drafts)", 0.75),
    ("quality_reviewer", "4. Quality Reviewer Agent (Audit & Polish)", 1.00),
)

_DEFAULT_FORM_VALUES: dict[str, Any] = {
    "input_business_name": "Neighborhood Artisan Bakery — Seasonal Whole-Grain Loaf",
    "input_objective": "Introduce our new seasonal whole-grain sourdough loaf and encourage weekend store visits",
    "input_audience": "Local neighborhood shoppers, families, and health-conscious bread enthusiasts",
    "input_region": "Local / Regional",
    "input_tone": "friendly, informative, and community-focused",
    "input_channels": ["linkedin", "email"],
    "input_differentiators": "Stone-ground local whole grains, baked fresh daily before 7 AM",
    "input_constraints": "Do not invent unverified health claims or guaranteed discounts",
    "input_dates": "Weekend launch (Friday–Sunday)",
}


def init_session_state() -> None:
    """Initialize required Streamlit session state keys safely."""
    for key, default in _DEFAULT_FORM_VALUES.items():
        if key not in st.session_state:
            st.session_state[key] = list(default) if isinstance(default, list) else default
    st.session_state.setdefault("campaign_result", None)
    st.session_state.setdefault("campaign_error", None)
    st.session_state.setdefault("execution_trace", [])
    st.session_state.setdefault("demo_mode_notice", False)


def reset_campaign_state() -> None:
    """Clear stored campaign results and restore form inputs to defaults."""
    for key, default in _DEFAULT_FORM_VALUES.items():
        st.session_state[key] = list(default) if isinstance(default, list) else default
    st.session_state["campaign_result"] = None
    st.session_state["campaign_error"] = None
    st.session_state["execution_trace"] = []
    st.session_state["demo_mode_notice"] = False


def build_campaign_request_from_inputs(
    *,
    business_name: str,
    objective: str,
    target_audience: str,
    region: str,
    tone: str,
    channels: list[str],
    differentiators: str = "",
    constraints_text: str = "",
    campaign_dates: str = "",
) -> CampaignRequest:
    """Validate and convert Streamlit form inputs into a CampaignRequest."""
    if not business_name.strip():
        raise CampaignValidationError("Please enter a Business / Product Name.")
    if not objective.strip():
        raise CampaignValidationError("Please enter a Campaign Objective.")
    if not channels:
        raise CampaignValidationError("Please select at least one target platform.")

    constraints = [
        line.strip()
        for line in constraints_text.splitlines()
        if line.strip()
    ]
    payload: dict[str, Any] = {
        "product_or_service": business_name.strip(),
        "objective": objective.strip(),
        "target_audience": target_audience.strip(),
        "region": region.strip() or "Global",
        "channels": list(channels),
        "tone": tone.strip() or "professional, informative, and authentic",
        "offer_or_differentiators": differentiators.strip(),
        "constraints": constraints,
        "campaign_dates": campaign_dates.strip(),
        "raw_request": f"{business_name.strip()}: {objective.strip()}",
    }
    return parse_campaign_request(payload)


def _render_sidebar() -> tuple[bool, bool, int]:
    """Render sidebar configuration, credential status, and reset action."""
    with st.sidebar:
        st.header("Pipeline Controls")
        google_ready = get_api_key() is not None
        tavily_ready = get_tavily_api_key() is not None

        st.subheader("Environment Status")
        st.markdown(
            f"- **Gemini API Key:** {'Configured' if google_ready else 'Not configured'}"
        )
        st.markdown(
            f"- **Tavily Search Key:** {'Configured' if tavily_ready else 'Not configured (graceful fallback)'}"
        )
        st.caption(f"Model: `{DEFAULT_MODEL_NAME}`")

        st.divider()
        run_mode = st.radio(
            "Execution Mode",
            options=["Live Campaign (Gemini + Tavily)", "Offline Demo Preview"],
            index=0 if google_ready else 1,
            help="Live mode uses LangGraph + Gemini + Tavily. Demo mode runs the full LangGraph pipeline offline with clearly labeled sample data.",
        )
        demo_mode = run_mode == "Offline Demo Preview"
        include_reviewer = st.checkbox(
            "Enable Quality Reviewer Agent",
            value=True,
            help="Runs the Quality Reviewer Agent with bounded revision loops.",
        )
        max_revisions = st.slider(
            "Max Revision Passes",
            min_value=0,
            max_value=MAX_REVIEW_REVISIONS,
            value=MAX_REVIEW_REVISIONS,
            disabled=not include_reviewer,
        )

        st.divider()
        st.button(
            "Reset Campaign",
            use_container_width=True,
            key="btn_reset_sidebar",
            on_click=reset_campaign_state,
        )

        st.info(
            "Responsible AI Guardrail: All generated outputs are drafts requiring human approval. "
            "No social posts or emails are ever published automatically."
        )

    return demo_mode, include_reviewer, max_revisions


def _render_input_form() -> tuple[bool, dict[str, Any]]:
    """Render the campaign input form and return (submitted, form_values)."""
    with st.form("campaign_input_form", clear_on_submit=False):
        st.subheader("Campaign Brief Input")
        col1, col2 = st.columns(2)
        with col1:
            business_name = st.text_input(
                "Business / Product Name *",
                key="input_business_name",
                placeholder="e.g., Neighborhood Artisan Bakery — Whole-Grain Loaf",
            )
            target_audience = st.text_input(
                "Target Audience",
                key="input_audience",
                placeholder="e.g., Local shoppers and busy families",
            )
            tone = st.text_input(
                "Brand Tone",
                key="input_tone",
                placeholder="e.g., friendly, informative, authentic",
            )
        with col2:
            objective = st.text_area(
                "Campaign Objective *",
                key="input_objective",
                height=108,
                placeholder="e.g., Launch our seasonal product and drive weekend store visits",
            )
            region = st.text_input(
                "Market / Location",
                key="input_region",
                placeholder="e.g., Global, United States, Austin TX",
            )

        channels = st.multiselect(
            "Platform Selection *",
            options=list(SUPPORTED_CHANNELS),
            format_func=lambda ch: CHANNEL_LABELS.get(ch, ch.title()),
            key="input_channels",
            help="Only selected platforms will be generated and displayed.",
        )

        with st.expander("Optional Campaign Details (Differentiators, Constraints, Dates)"):
            differentiators = st.text_input(
                "Offer or Differentiators",
                key="input_differentiators",
            )
            constraints_text = st.text_area(
                "Constraints (one per line)",
                key="input_constraints",
                height=68,
            )
            campaign_dates = st.text_input(
                "Campaign Dates / Timeline",
                key="input_dates",
            )

        submitted = st.form_submit_button(
            "Generate Campaign",
            type="primary",
            use_container_width=True,
        )

    return submitted, {
        "business_name": business_name,
        "objective": objective,
        "target_audience": target_audience,
        "region": region,
        "tone": tone,
        "channels": channels,
        "differentiators": differentiators,
        "constraints_text": constraints_text,
        "campaign_dates": campaign_dates,
    }


def _execute_campaign(
    request: CampaignRequest,
    *,
    demo_mode: bool,
    include_reviewer: bool,
    max_revisions: int,
) -> None:
    """Execute the LangGraph multi-agent workflow with live progress updates."""
    st.session_state["campaign_error"] = None
    st.session_state["execution_trace"] = []

    stage_labels = {key: label for key, label, _ in STAGE_ORDER}
    stage_progress = {key: pct for key, _, pct in STAGE_ORDER}

    with st.status("Executing LangGraph Multi-Agent Workflow...", expanded=True) as status_box:
        progress_bar = st.progress(0.05, text="Initializing LangGraph shared state...")
        trace_placeholder = st.empty()

        def on_stage_update(node_name: str, state_snapshot: dict[str, Any]) -> None:
            label = stage_labels.get(node_name, node_name)
            pct = stage_progress.get(node_name, 0.5)
            revision_count = int(state_snapshot.get("revision_count") or 0)
            note = label
            if node_name == "content_generator" and revision_count > 0:
                note = f"{label} (Revision pass #{revision_count})"
            elif node_name == "quality_reviewer":
                review_status = (state_snapshot.get("quality_review") or {}).get("status")
                if review_status:
                    note = f"{label} — status: `{review_status}`"

            st.session_state["execution_trace"].append(note)
            progress_bar.progress(pct, text=note)
            trace_placeholder.markdown(
                "\n".join(f"- {item}" for item in st.session_state["execution_trace"])
            )

        model_override = (
            DemoShowcaseChatModel(
                goal=request.product_or_service,
                channels=list(request.channels),
            )
            if demo_mode
            else None
        )

        result = workflow.run_campaign_sync(
            request,
            model=model_override,
            include_reviewer=include_reviewer,
            max_revisions=max_revisions,
            require_api_key=not demo_mode,
            on_stage_update=on_stage_update,
        )

        st.session_state["campaign_result"] = result
        st.session_state["demo_mode_notice"] = demo_mode
        progress_bar.progress(1.0, text="LangGraph workflow finished.")
        status_box.update(
            label=f"Workflow completed (status: {result.status.upper()})",
            state="complete" if result.status != "error" else "error",
            expanded=False,
        )


def _render_research_and_audience_tab(result: CampaignResult) -> None:
    """Render Market Research, Source URLs, and Audience Analysis."""
    st.subheader("Market Research & Source URLs")
    if result.research_report is None:
        st.info("No market research report was produced for this run.")
    else:
        report = result.research_report
        st.markdown(
            f"**Status:** `{report.status}` &nbsp;|&nbsp; **Topic:** {report.topic}"
        )
        st.write(report.summary)

        if report.findings:
            for idx, finding in enumerate(report.findings, start=1):
                with st.expander(
                    f"Finding {idx}: [{finding.type} | {finding.confidence}] {finding.finding}",
                    expanded=idx <= 2,
                ):
                    if finding.evidence:
                        st.markdown(f"**Evidence:** {finding.evidence}")
                    if finding.source_urls:
                        st.markdown("**Source URLs:**")
                        for url in finding.source_urls:
                            st.markdown(f"- [{url}]({url})")
                    else:
                        st.caption("No external source URL attached; verify manually.")
        else:
            st.warning("No structured findings returned by Market Research Agent.")

        if result.sources:
            st.markdown("**All Cited Sources:**")
            for url in result.sources:
                st.markdown(f"- [{url}]({url})")

        if report.limitations:
            with st.expander("Research Limitations"):
                for lim in report.limitations:
                    st.markdown(f"- {lim}")

    st.divider()
    st.subheader("Audience Analysis")
    st.markdown(f"- **Target Audience (Input):** {result.campaign_request.target_audience}")
    st.markdown(f"- **Market / Location:** {result.campaign_request.region}")
    if result.strategy_brief:
        st.markdown(
            f"- **Strategist Audience Segment:** {result.strategy_brief.target_audience}"
        )
    if result.research_report:
        audience_needs = [
            f for f in result.research_report.findings if f.type == "audience_need"
        ]
        if audience_needs:
            st.markdown("**Observed Audience Needs:**")
            for item in audience_needs:
                st.markdown(f"- ({item.confidence} confidence) {item.finding}")


def _render_strategy_and_plan_tab(result: CampaignResult) -> None:
    """Render Marketing Strategy Brief and Campaign Plan."""
    brief = result.strategy_brief
    if brief is None:
        st.warning("No validated strategy brief is available for this run.")
        return

    st.subheader(f"Marketing Strategy: {brief.campaign_name}")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Objective:** {brief.objective}")
        st.markdown(f"**Positioning:** {brief.positioning}")
        st.markdown(f"**Key Message:** {brief.key_message}")
    with c2:
        st.markdown(f"**Tone:** {brief.tone}")
        st.markdown(f"**Call to Action:** {brief.call_to_action}")
        st.markdown(
            f"**Keywords:** {', '.join(brief.keywords) if brief.keywords else 'None'}"
        )

    if brief.supporting_points:
        with st.expander("Supporting Points & Success Metrics", expanded=True):
            st.markdown("**Supporting Points:**")
            for pt in brief.supporting_points:
                st.markdown(f"- {pt}")
            if brief.success_metrics:
                st.markdown("**Success Metrics:**")
                for metric in brief.success_metrics:
                    st.markdown(f"- {metric}")

    st.subheader("Campaign Plan")
    selected_set = set(result.campaign_request.channels)
    plan_items = [
        item
        for item in brief.content_plan
        if item.channel.strip().lower() in selected_set
    ]
    if plan_items:
        st.table(
            [
                {
                    "Day / Date": item.day_or_date,
                    "Platform": CHANNEL_LABELS.get(item.channel.lower(), item.channel),
                    "Topic": item.topic,
                    "Purpose": item.purpose,
                }
                for item in plan_items
            ]
        )
    else:
        st.info("No channel-specific content plan entries were specified.")

    if brief.assumptions or brief.claims_to_verify:
        with st.expander("Strategy Assumptions & Claims to Verify"):
            if brief.assumptions:
                st.markdown("**Assumptions:**")
                for item in brief.assumptions:
                    st.markdown(f"- {item}")
            if brief.claims_to_verify:
                st.markdown("**Claims Requiring Verification:**")
                for item in brief.claims_to_verify:
                    st.markdown(f"- {item}")


def _render_channel_content_tab(result: CampaignResult) -> None:
    """Render generated content ONLY for the platforms selected by the user."""
    selected_channels = list(result.campaign_request.channels)
    st.caption(
        "All generated content is labeled as a draft for human review. "
        "Only user-selected platforms are displayed."
    )

    if result.generated_content is None or not result.generated_content.drafts:
        st.warning("No channel content drafts were generated.")
        return

    drafts_by_channel = {
        draft.channel: draft
        for draft in result.generated_content.drafts
        if draft.channel in selected_channels
    }

    for channel in selected_channels:
        section_title = CHANNEL_SECTION_TITLES.get(channel, f"{channel.title()} Content")
        st.subheader(section_title)
        draft = drafts_by_channel.get(channel)
        if draft is None:
            st.info(f"No draft returned for {CHANNEL_LABELS.get(channel, channel)}.")
            continue

        with st.container(border=True):
            st.markdown("**Status:** `DRAFT — HUMAN APPROVAL REQUIRED`")
            if draft.title_or_subject:
                label = "Subject" if channel == "email" else "Title / Hook"
                st.markdown(f"**{label}:** {draft.title_or_subject}")
            st.markdown(draft.body)
            if draft.call_to_action:
                st.markdown(f"**Call to Action:** {draft.call_to_action}")
            if draft.hashtags:
                st.markdown(f"**Hashtags:** {' '.join(draft.hashtags)}")
            if draft.notes:
                with st.expander("Editorial Notes"):
                    for note in draft.notes:
                        st.markdown(f"- {note}")


def _render_quality_review_tab(result: CampaignResult) -> None:
    """Render Quality Review status and Improvement Suggestions."""
    review = result.quality_review
    if review is None:
        st.info("Quality Reviewer Agent was skipped or did not return a review.")
        return

    st.subheader("Quality Review")
    st.markdown(
        f"**Review Status:** `{review.status.upper()}` &nbsp;|&nbsp; "
        f"**Passes Completed:** {len(result.review_history) or 1}"
    )

    if review.policy_or_compliance_flags:
        st.error(
            "Policy / Compliance Flags: " + "; ".join(review.policy_or_compliance_flags)
        )

    st.subheader("Improvement Suggestions")
    if review.revision_instructions:
        for suggestion in review.revision_instructions:
            st.markdown(f"- {suggestion}")
    else:
        st.success("No further revision instructions; drafts meet quality checks.")

    if review.issues:
        with st.expander("Issues Identified", expanded=True):
            for issue in review.issues:
                st.markdown(f"- {issue}")

    if review.factual_claims_to_verify:
        with st.expander("Factual Claims to Verify Before Publishing", expanded=True):
            for claim in review.factual_claims_to_verify:
                st.markdown(f"- {claim}")

    if len(result.review_history) > 1:
        with st.expander("Revision Pass History"):
            for idx, hist in enumerate(result.review_history, start=1):
                st.markdown(
                    f"**Pass {idx}:** status=`{hist.status}`, "
                    f"issues={len(hist.issues)}, "
                    f"suggestions={len(hist.revision_instructions)}"
                )


def _render_results_dashboard(result: CampaignResult) -> None:
    """Render the full tabbed results dashboard and Markdown download."""
    st.divider()
    st.header("Campaign Results Dashboard")

    if st.session_state.get("demo_mode_notice"):
        st.info(
            "Offline Demo Preview: Output uses fictional sample data. "
            "Configure GOOGLE_API_KEY (and TAVILY_API_KEY) for live Gemini and Tavily results."
        )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Workflow Status", result.status.upper())
    m2.metric(
        "Selected Platforms",
        ", ".join(CHANNEL_LABELS.get(c, c) for c in result.campaign_request.channels),
    )
    m3.metric("Sources Cited", len(result.sources))
    m4.metric(
        "Quality Review",
        result.quality_review.status.upper() if result.quality_review else "SKIPPED",
    )

    if result.error:
        st.error(f"Pipeline Error Summary: {redact_secrets(result.error)}")

    if result.warnings:
        with st.expander(f"Assumptions & Warnings ({len(result.warnings)})", expanded=False):
            for warning in result.warnings:
                st.markdown(f"- {redact_secrets(warning)}")

    markdown_report = workflow.format_campaign_markdown(result)
    col_dl, col_reset = st.columns([3, 1])
    with col_dl:
        st.download_button(
            label="Download Campaign as Markdown",
            data=markdown_report,
            file_name="omni_channel_campaign_report.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with col_reset:
        st.button(
            "Reset Campaign",
            use_container_width=True,
            key="btn_reset_results",
            on_click=reset_campaign_state,
        )

    tab_research, tab_strategy, tab_channels, tab_review, tab_export = st.tabs(
        [
            "Market Research & Audience",
            "Strategy & Campaign Plan",
            "Channel Content",
            "Quality Review & Improvements",
            "Markdown & JSON",
        ]
    )

    with tab_research:
        _render_research_and_audience_tab(result)
    with tab_strategy:
        _render_strategy_and_plan_tab(result)
    with tab_channels:
        _render_channel_content_tab(result)
    with tab_review:
        _render_quality_review_tab(result)
    with tab_export:
        st.subheader("Markdown Preview")
        st.markdown(markdown_report)
        with st.expander("Structured CampaignResult JSON"):
            st.code(result.model_dump_json(indent=2), language="json")


def main() -> None:
    """Render the Streamlit Omni-Channel Marketing Strategist application."""
    st.set_page_config(
        page_title="Omni-Channel Marketing Strategist Agent",
        page_icon="📣",
        layout="wide",
    )
    init_session_state()

    st.title("Omni-Channel Marketing Strategist Agent")
    st.markdown(
        "LangChain + LangGraph multi-agent marketing strategist powered by **Google Gemini** "
        "and **Tavily Search** — generating research-backed strategy briefs, channel-specific drafts, "
        "and bounded quality reviews."
    )

    demo_mode, include_reviewer, max_revisions = _render_sidebar()
    submitted, form_values = _render_input_form()

    if submitted:
        try:
            campaign_req = build_campaign_request_from_inputs(**form_values)
            _execute_campaign(
                campaign_req,
                demo_mode=demo_mode,
                include_reviewer=include_reviewer,
                max_revisions=max_revisions,
            )
        except (CampaignValidationError, ConfigurationError) as exc:
            st.session_state["campaign_error"] = redact_secrets(str(exc))
        except Exception as exc:
            st.session_state["campaign_error"] = (
                f"Campaign generation failed: {redact_secrets(str(exc))}"
            )

    if st.session_state.get("campaign_error"):
        st.error(st.session_state["campaign_error"])

    result = st.session_state.get("campaign_result")
    if isinstance(result, CampaignResult):
        _render_results_dashboard(result)


if __name__ == "__main__":
    main()
