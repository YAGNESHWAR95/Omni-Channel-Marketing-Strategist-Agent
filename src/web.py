"""FastAPI web application and interactive UI for the Omni-Channel Marketing Strategist."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import BaseModel, Field

from src.config import (
    DEFAULT_MODEL_NAME,
    ConfigurationError,
    configure_logging,
    get_api_key,
    redact_secrets,
    validate_credentials,
)
from src.schemas import SUPPORTED_CHANNELS, CampaignValidationError, normalize_channels
from src.workflow import run_campaign

logger = configure_logging()

app = FastAPI(
    title="Omni-Channel Marketing Strategist Agent",
    description="Google ADK multi-agent system for market research, campaign strategy, and channel-specific drafts.",
    version="1.0.0",
)


class CampaignApiRequest(BaseModel):
    """HTTP payload for running a marketing campaign."""

    goal: str = Field(..., min_length=3)
    target_audience: str = ""
    region: str = "Global"
    channels: list[str] = Field(default_factory=lambda: ["linkedin", "email"])
    tone: str = "professional, informative, and authentic"
    include_reviewer: bool = True


class _DemoShowcaseLlm(BaseLlm):
    """Offline showcase LLM for demonstrating the full pipeline without live API keys."""

    model: str = DEFAULT_MODEL_NAME
    goal: str = "Seasonal whole-grain loaf"
    channels: list[str] = Field(default_factory=lambda: ["linkedin", "email"])

    @staticmethod
    def _instruction_text(llm_request: LlmRequest) -> str:
        if not llm_request.config or not llm_request.config.system_instruction:
            return ""
        si = llm_request.config.system_instruction
        if isinstance(si, str):
            return si
        if isinstance(si, types.Content) and si.parts:
            return "\n".join(p.text or "" for p in si.parts)
        return str(si)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        del stream
        inst = self._instruction_text(llm_request)
        if "Market Research Agent" in inst:
            payload: dict[str, Any] = {
                "status": "success",
                "topic": self.goal,
                "summary": (
                    f"[DEMO PREVIEW] Simulated research context for '{self.goal}'. "
                    "Buyers respond strongly to transparent product benefits and clear next steps."
                ),
                "findings": [
                    {
                        "finding": "Audiences engage more with practical, story-driven product updates than generic promotions.",
                        "type": "audience_need",
                        "confidence": "medium",
                        "evidence": "Fictional demonstration finding (configure GOOGLE_API_KEY for live Google Search).",
                        "source_urls": ["https://example.org/demo-market-insights"],
                    },
                    {
                        "finding": "Consistent messaging across professional and direct channels reinforces campaign recall.",
                        "type": "opportunity",
                        "confidence": "medium",
                        "evidence": "Fictional demonstration finding for omni-channel alignment.",
                        "source_urls": ["https://example.org/demo-channel-strategy"],
                    },
                ],
                "limitations": [
                    "Demo preview uses fictional sample data; run Live Campaign with GOOGLE_API_KEY for real search citations."
                ],
            }
        elif "Content Strategist Agent" in inst:
            payload = {
                "campaign_name": f"Demo Campaign: {self.goal[:48]}",
                "objective": f"Build awareness and drive action for {self.goal}.",
                "target_audience": "Prospective customers seeking practical value",
                "positioning": "Clear, authentic, audience-first value proposition.",
                "key_message": f"Discover how {self.goal} solves everyday needs with real quality.",
                "supporting_points": [
                    "Clear benefit tailored to target audience priorities",
                    "Consistent call-to-action across requested channels",
                ],
                "keywords": ["launch", "omni-channel", "customer value"],
                "channels": self.channels,
                "tone": "friendly, clear, and trustworthy",
                "call_to_action": "Explore the offer and connect with our team today.",
                "success_metrics": ["Engagement rate", "Click-through rate", "Qualified inquiries"],
                "content_plan": [
                    {
                        "day_or_date": "Day 1",
                        "channel": ch,
                        "topic": f"Launch spotlight on {ch}",
                        "purpose": "Awareness & initial conversion",
                    }
                    for ch in self.channels
                ],
                "assumptions": ["Demo preview assumes fictional baseline market conditions."],
                "claims_to_verify": ["Verify product specifications, pricing, and availability before publishing."],
            }
        elif "Content Generator Agent" in inst:
            payload = {
                "campaign_name": f"Demo Campaign: {self.goal[:48]}",
                "drafts": [
                    {
                        "channel": ch,
                        "title_or_subject": f"[{ch.upper()} DEMO] Spotlight on {self.goal[:40]}",
                        "body": (
                            f"Sample {ch} draft for: {self.goal}.\n\n"
                            "Highlight the core customer benefit, share one concrete proof point, "
                            "and invite readers to take the next step."
                        ),
                        "call_to_action": "Learn more or visit us this week.",
                        "hashtags": ["#MarketingStrategy", "#Launch"] if ch in {"linkedin", "x"} else [],
                        "notes": ["Demo draft — human approval required before publishing."],
                    }
                    for ch in self.channels
                ],
                "status": "draft",
            }
        else:
            payload = {
                "status": "pass",
                "issues": [],
                "revision_instructions": [],
                "factual_claims_to_verify": [
                    "Confirm all product claims and dates against verified business records."
                ],
                "policy_or_compliance_flags": [],
            }

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=json.dumps(payload))],
            )
        )


def _to_workflow_payload(body: CampaignApiRequest) -> dict[str, Any]:
    channels = normalize_channels(body.channels)
    if not channels:
        channels = ["linkedin", "email"]
    return {
        "product_or_service": body.goal.strip(),
        "objective": body.goal.strip(),
        "target_audience": body.target_audience.strip(),
        "region": body.region.strip() or "Global",
        "channels": channels,
        "tone": body.tone.strip() or "professional, informative, and authentic",
        "raw_request": body.goal.strip(),
    }


@app.get("/api/health")
async def health() -> dict[str, Any]:
    """Return service health and configuration status without exposing secrets."""
    return {
        "status": "ok",
        "model": DEFAULT_MODEL_NAME,
        "api_key_configured": get_api_key() is not None,
        "supported_channels": list(SUPPORTED_CHANNELS),
    }


@app.post("/api/campaign")
async def create_campaign(body: CampaignApiRequest) -> dict[str, Any]:
    """Run the live Google ADK multi-agent marketing pipeline."""
    try:
        validate_credentials()
    except ConfigurationError as exc:
        raise HTTPException(status_code=503, detail=redact_secrets(str(exc))) from exc

    try:
        payload = _to_workflow_payload(body)
        result = await run_campaign(
            payload,
            include_reviewer=body.include_reviewer,
            timeout_seconds=50.0,
        )
        return result.model_dump()
    except CampaignValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        safe_msg = redact_secrets(str(exc))
        logger.error("API campaign execution failed: %s", safe_msg)
        raise HTTPException(status_code=500, detail=safe_msg) from exc


@app.post("/api/demo")
async def run_demo_campaign(body: CampaignApiRequest) -> dict[str, Any]:
    """Run an offline demonstration workflow with clearly labeled fictional data."""
    try:
        payload = _to_workflow_payload(body)
        demo_llm = _DemoShowcaseLlm(
            goal=payload["product_or_service"],
            channels=list(payload["channels"]),
        )
        result = await run_campaign(
            payload,
            model=demo_llm,
            include_reviewer=body.include_reviewer,
            require_api_key=False,
        )
        data = result.model_dump()
        data["warnings"] = [
            "DEMO MODE: Simulated output using fictional sample data. Configure GOOGLE_API_KEY for live Google Search and Gemini results.",
            *data.get("warnings", []),
        ]
        return data
    except CampaignValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    """Serve the interactive web dashboard."""
    return _HTML_PAGE


_HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Omni-Channel Marketing Strategist Agent</title>
  <style>
    :root {
      --bg: #0b1020;
      --surface: #121a2f;
      --surface-2: #18233f;
      --border: #263459;
      --text: #e8eefc;
      --muted: #9eb0d6;
      --accent: #4f8cff;
      --accent-2: #22c55e;
      --warn: #f59e0b;
      --err: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top right, #162244, var(--bg) 55%);
      color: var(--text);
      line-height: 1.55;
      min-height: 100vh;
    }
    .container { max-width: 1080px; margin: 0 auto; padding: 32px 20px 64px; }
    header {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 16px; margin-bottom: 24px; border-bottom: 1px solid var(--border); padding-bottom: 18px;
    }
    h1 { margin: 0; font-size: 1.65rem; letter-spacing: -0.02em; }
    .subtitle { margin: 4px 0 0; color: var(--muted); font-size: 0.95rem; }
    .pill {
      display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px;
      border-radius: 999px; font-size: 0.82rem; font-weight: 600;
      background: var(--surface-2); border: 1px solid var(--border);
    }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--warn); }
    .dot.ok { background: var(--accent-2); }
    .grid { display: grid; grid-template-columns: 360px 1fr; gap: 22px; align-items: start; }
    @media (max-width: 880px) { .grid { grid-template-columns: 1fr; } }
    .card {
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 20px; box-shadow: 0 10px 30px rgba(0,0,0,0.22);
    }
    label { display: block; font-size: 0.85rem; font-weight: 600; color: var(--muted); margin: 12px 0 6px; }
    label:first-child { margin-top: 0; }
    textarea, input[type="text"] {
      width: 100%; background: var(--bg); color: var(--text); border: 1px solid var(--border);
      border-radius: 8px; padding: 10px 12px; font-size: 0.92rem; font-family: inherit;
    }
    textarea:focus, input[type="text"]:focus { outline: 2px solid var(--accent); border-color: transparent; }
    .channels { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 6px; }
    .check {
      display: flex; align-items: center; gap: 8px; padding: 8px 10px;
      background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
      font-size: 0.88rem; cursor: pointer; margin: 0; color: var(--text); font-weight: 500;
    }
    .btns { display: flex; flex-direction: column; gap: 10px; margin-top: 18px; }
    button {
      border: 0; border-radius: 9px; padding: 11px 16px; font-size: 0.92rem; font-weight: 600;
      cursor: pointer; transition: opacity .15s ease, transform .1s ease;
    }
    button:hover { opacity: 0.92; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .btn-primary { background: var(--accent); color: #fff; }
    .btn-secondary { background: var(--surface-2); color: var(--text); border: 1px solid var(--border); }
    .pipeline {
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 18px;
    }
    @media (max-width: 640px) { .pipeline { grid-template-columns: 1fr 1fr; } }
    .step {
      background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
      padding: 10px 12px; font-size: 0.82rem; color: var(--muted);
    }
    .step.active { border-color: var(--accent); color: var(--text); }
    .step.done { border-color: var(--accent-2); color: var(--text); }
    .section { margin-bottom: 18px; }
    .section h2 { margin: 0 0 10px; font-size: 1.05rem; color: var(--text); }
    .badge {
      display: inline-block; font-size: 0.75rem; font-weight: 700; padding: 3px 8px;
      border-radius: 6px; text-transform: uppercase; letter-spacing: 0.03em;
      background: rgba(79, 140, 255, 0.16); color: #9ec0ff;
    }
    .badge.warn { background: rgba(245, 158, 11, 0.16); color: #fcd34d; }
    .badge.ok { background: rgba(34, 197, 94, 0.16); color: #86efac; }
    .draft-card {
      background: var(--bg); border: 1px solid var(--border); border-radius: 10px;
      padding: 14px; margin-top: 10px;
    }
    .draft-header { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    pre { white-space: pre-wrap; font-family: inherit; margin: 10px 0; font-size: 0.92rem; }
    .copy-btn { padding: 5px 10px; font-size: 0.78rem; background: var(--surface-2); color: var(--text); border: 1px solid var(--border); }
    ul { margin: 8px 0; padding-left: 20px; }
    a { color: #8cb4ff; word-break: break-all; }
    .alert {
      padding: 12px 14px; border-radius: 10px; margin-bottom: 14px; font-size: 0.9rem;
      background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.45); color: #fecaca;
    }
    .muted { color: var(--muted); font-size: 0.88rem; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>Omni-Channel Marketing Strategist Agent</h1>
        <p class="subtitle">Google ADK Sequential Pipeline: Market Research &rarr; Strategy Brief &rarr; Channel Drafts &rarr; Quality Review</p>
      </div>
      <div class="pill" id="health-pill">
        <span class="dot" id="health-dot"></span>
        <span id="health-text">Checking status...</span>
      </div>
    </header>

    <div class="grid">
      <div class="card">
        <form id="campaign-form">
          <label for="goal">Product / Campaign Goal *</label>
          <textarea id="goal" rows="3" required placeholder="e.g., Launch our seasonal whole-grain sourdough loaf and encourage weekend bakery visits">Launch our seasonal whole-grain sourdough loaf and encourage weekend bakery visits</textarea>

          <label for="audience">Target Audience</label>
          <input id="audience" type="text" placeholder="e.g., Local neighborhood shoppers and families" value="Local neighborhood shoppers" />

          <label for="tone">Brand Tone</label>
          <input id="tone" type="text" placeholder="e.g., friendly, informative, community-focused" value="friendly, informative, community-focused" />

          <label>Target Channels</label>
          <div class="channels">
            <label class="check"><input type="checkbox" name="channel" value="linkedin" checked /> LinkedIn</label>
            <label class="check"><input type="checkbox" name="channel" value="x" /> X (Twitter)</label>
            <label class="check"><input type="checkbox" name="channel" value="blog" /> Blog</label>
            <label class="check"><input type="checkbox" name="channel" value="email" checked /> Email</label>
          </div>

          <label class="check" style="margin-top: 14px;">
            <input type="checkbox" id="include-reviewer" checked />
            Include Quality Review Agent
          </label>

          <div class="btns">
            <button type="submit" class="btn-primary" id="btn-live">Run Live Campaign (Google ADK)</button>
            <button type="button" class="btn-secondary" id="btn-demo">Run Offline Demo Preview</button>
          </div>
          <p class="muted" style="margin-top: 10px;">
            All outputs are generated as drafts for human review. No content is published automatically.
          </p>
        </form>
      </div>

      <div>
        <div class="pipeline">
          <div class="step" id="step-1">1. Market Research</div>
          <div class="step" id="step-2">2. Strategy Brief</div>
          <div class="step" id="step-3">3. Channel Drafts</div>
          <div class="step" id="step-4">4. Quality Review</div>
        </div>

        <div id="error-box" class="alert" style="display:none;"></div>
        <div id="results" class="card">
          <p class="muted" style="margin:0;">
            Enter a campaign goal and run either <strong>Live Campaign</strong> (requires <code>GOOGLE_API_KEY</code>) or <strong>Offline Demo Preview</strong> to inspect the structured multi-agent outputs.
          </p>
        </div>
      </div>
    </div>
  </div>

  <script>
    const healthDot = document.getElementById("health-dot");
    const healthText = document.getElementById("health-text");
    const errorBox = document.getElementById("error-box");
    const resultsEl = document.getElementById("results");
    const steps = [1, 2, 3, 4].map(i => document.getElementById("step-" + i));

    async function loadHealth() {
      try {
        const res = await fetch("/api/health");
        const data = await res.json();
        if (data.api_key_configured) {
          healthDot.classList.add("ok");
          healthText.textContent = "Live Ready (" + data.model + ")";
        } else {
          healthText.textContent = "Demo Ready (GOOGLE_API_KEY not set)";
        }
      } catch {
        healthText.textContent = "Status unavailable";
      }
    }
    loadHealth();

    function getPayload() {
      const channels = Array.from(document.querySelectorAll('input[name="channel"]:checked')).map(el => el.value);
      return {
        goal: document.getElementById("goal").value.trim(),
        target_audience: document.getElementById("audience").value.trim(),
        tone: document.getElementById("tone").value.trim(),
        channels: channels.length ? channels : ["linkedin"],
        include_reviewer: document.getElementById("include-reviewer").checked
      };
    }

    function setRunning(running) {
      document.getElementById("btn-live").disabled = running;
      document.getElementById("btn-demo").disabled = running;
      steps.forEach((s, idx) => {
        s.classList.remove("active", "done");
        if (running && idx === 0) s.classList.add("active");
      });
    }

    function escapeHtml(str) {
      return String(str ?? "").replace(/[&<>"']/g, m => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }[m]));
    }

    function renderResult(data) {
      steps.forEach(s => { s.classList.remove("active"); s.classList.add("done"); });
      const parts = [];

      parts.push(`<div class="section">
        <span class="badge ${data.status === "completed" ? "ok" : "warn"}">Status: ${escapeHtml(data.status)}</span>
        <span class="muted" style="margin-left:10px;">Channels: ${escapeHtml((data.campaign_request?.channels || []).join(", "))}</span>
      </div>`);

      if (data.warnings?.length) {
        parts.push(`<div class="section"><h2>Assumptions & Warnings</h2><ul>${
          data.warnings.map(w => `<li>${escapeHtml(w)}</li>`).join("")
        }</ul></div>`);
      }

      if (data.research_report) {
        const r = data.research_report;
        parts.push(`<div class="section">
          <h2>1. Market Research (${escapeHtml(r.status)})</h2>
          <p>${escapeHtml(r.summary)}</p>
          <ul>${(r.findings || []).map(f => `
            <li>
              <strong>[${escapeHtml(f.type)} | ${escapeHtml(f.confidence)}]</strong> ${escapeHtml(f.finding)}
              ${f.source_urls?.length ? `<br/><span class="muted">Sources: ${f.source_urls.map(u => `<a href="${escapeHtml(u)}" target="_blank" rel="noopener">${escapeHtml(u)}</a>`).join(", ")}</span>` : ""}
            </li>`).join("")}</ul>
        </div>`);
      }

      if (data.strategy_brief) {
        const b = data.strategy_brief;
        parts.push(`<div class="section">
          <h2>2. Strategy Brief: ${escapeHtml(b.campaign_name)}</h2>
          <p><strong>Objective:</strong> ${escapeHtml(b.objective)}<br/>
          <strong>Key Message:</strong> ${escapeHtml(b.key_message)}<br/>
          <strong>CTA:</strong> ${escapeHtml(b.call_to_action)}<br/>
          <strong>Keywords:</strong> ${escapeHtml((b.keywords || []).join(", "))}</p>
        </div>`);
      }

      if (data.generated_content?.drafts?.length) {
        parts.push(`<div class="section"><h2>3. Channel Drafts <span class="badge warn">Draft - Human Approval Required</span></h2>${
          data.generated_content.drafts.map((d, idx) => `
            <div class="draft-card">
              <div class="draft-header">
                <strong>${escapeHtml(d.channel.toUpperCase())}: ${escapeHtml(d.title_or_subject)}</strong>
                <button type="button" class="copy-btn" data-copy="${idx}">Copy Draft</button>
              </div>
              <pre id="draft-body-${idx}">${escapeHtml(d.body)}\n\nCTA: ${escapeHtml(d.call_to_action)}${d.hashtags?.length ? "\n" + escapeHtml(d.hashtags.join(" ")) : ""}</pre>
            </div>`).join("")
        }</div>`);
      }

      if (data.quality_review) {
        const q = data.quality_review;
        parts.push(`<div class="section">
          <h2>4. Quality Review</h2>
          <span class="badge ${q.status === "pass" ? "ok" : "warn"}">${escapeHtml(q.status)}</span>
          ${q.issues?.length ? `<p><strong>Issues:</strong> ${escapeHtml(q.issues.join("; "))}</p>` : ""}
          ${q.factual_claims_to_verify?.length ? `<p><strong>Claims to Verify:</strong> ${escapeHtml(q.factual_claims_to_verify.join("; "))}</p>` : ""}
        </div>`);
      }

      resultsEl.innerHTML = parts.join("");
      resultsEl.querySelectorAll(".copy-btn").forEach(btn => {
        btn.addEventListener("click", () => {
          const text = document.getElementById("draft-body-" + btn.dataset.copy).textContent;
          navigator.clipboard?.writeText(text);
          btn.textContent = "Copied!";
          setTimeout(() => { btn.textContent = "Copy Draft"; }, 1200);
        });
      });
    }

    async function submitTo(endpoint) {
      errorBox.style.display = "none";
      setRunning(true);
      resultsEl.innerHTML = `<p class="muted" style="margin:0;">Running multi-agent workflow...</p>`;
      try {
        const res = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(getPayload())
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || "Request failed with status " + res.status);
        }
        renderResult(data);
      } catch (err) {
        steps.forEach(s => s.classList.remove("active", "done"));
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
        resultsEl.innerHTML = `<p class="muted" style="margin:0;">Fix the error above or try <strong>Run Offline Demo Preview</strong>.</p>`;
      } finally {
        document.getElementById("btn-live").disabled = false;
        document.getElementById("btn-demo").disabled = false;
      }
    }

    document.getElementById("campaign-form").addEventListener("submit", e => {
      e.preventDefault();
      submitTo("/api/campaign");
    });
    document.getElementById("btn-demo").addEventListener("click", () => submitTo("/api/demo"));
  </script>
</body>
</html>
"""
