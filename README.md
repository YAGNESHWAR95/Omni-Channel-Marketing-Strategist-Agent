# Omni-Channel Marketing Strategist Agent

An AI-powered multi-agent marketing assistant built with the **Google Agent Development Kit (ADK)** that transforms a campaign goal into source-backed market research, a structured strategy brief, channel-specific content drafts, and a bounded quality review.

<p align="center">
  <img src="omini%20marketing%20agent.png" alt="Omni-Channel Marketing Strategist Agent Architecture" width="700"/>
</p>

---

## Problem Statement

Small businesses and independent creators struggle to maintain a consistent, research-backed omni-channel presence because competitive research, campaign planning, and platform-specific copywriting require significant time and specialized skills.

## Solution

This project implements a deterministic, validated multi-agent pipeline using Google ADK:

1. **Market Research Agent (`Market_Research_Agent`)**
   - Uses ADK's `google_search` tool to gather market context, audience needs, trends, and competitor observations.
   - Outputs a validated `ResearchReport` with source URLs, confidence levels, and explicit limitations instead of fabricated claims.
2. **Content Strategist Agent (`Content_Strategist_Agent`)**
   - Reads the validated `campaign_request` and `research_report` from ADK session state.
   - Produces a structured `StrategyBrief` (objective, audience, positioning, key message, keywords, requested channels, CTA, success metrics, content plan, assumptions, and claims to verify) and persists it via `SaveBriefTool` (`save_content_brief_to_state`).
3. **Content Generator Agent (`Content_Generator_Agent`)**
   - Reads `strategy_brief` (and any `quality_review` feedback during revisions) from session state.
   - Generates separate `draft` entries **only** for requested channels (`linkedin`, `x`, `blog`, `email`).
4. **Quality Review Agent (`Quality_Review_Agent`) + Bounded Revision Loop**
   - Evaluates generated drafts for brief alignment, channel fit, factual support, CTA clarity, and compliance flags.
   - Supports up to `MAX_REVIEW_REVISIONS` (2) bounded revision passes; if issues remain after the limit, escalates status to `human_review` with preserved review history.

---

## Architecture & State Flow

```text
User Campaign Request (CLI / dict / string)
        │
        ▼
parse_campaign_request() + validate_credentials()
        │
        ▼
ADK Runner + InMemorySessionService
  └── SequentialAgent ("OmniChannel_Strategist_Orchestrator")
        ├── 1. Market_Research_Agent    ──► state["research_report"]
        ├── 2. Content_Strategist_Agent ──► SaveBriefTool / state["strategy_brief"]
        └── 3. Content_Generator_Agent  ──► state["generated_content"]
        │
        ▼
Quality_Review_Agent (bounded loop ≤ 2 revisions) ──► state["quality_review"]
        │
        ▼
CampaignResult (structured JSON + readable summary, sources, assumptions, warnings)
```

---

## Prerequisites

- **Python:** 3.10 or newer (CI tested on Python 3.12)
- **Google API Key:** Gemini Developer API key (`GOOGLE_API_KEY`) for live runs
- **Internet access:** Required for dependency installation and live Google Search/Gemini calls (unit tests run fully offline using mocks)

---

## Setup & Installation

### 1. Clone the repository

```bash
git clone https://github.com/YAGNESHWAR95/Omni-Channel-Marketing-Strategist-Agent.git
cd Omni-Channel-Marketing-Strategist-Agent
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy `.env.example` to `.env` and set your API key (never commit `.env`):

```dotenv
GOOGLE_API_KEY=replace_with_your_own_key
# Optional overrides:
# GEMINI_MODEL=gemini-2.5-flash
# REQUEST_TIMEOUT_SECONDS=120
```

---

## Running the Application

### CLI Mode

Interactive mode:

```bash
python main.py
```

Non-interactive CLI flags:

```bash
python main.py \
  --goal "Launch our seasonal whole-grain sourdough loaf and encourage weekend bakery visits" \
  --audience "Local neighborhood shoppers" \
  --channels linkedin,email \
  --tone "friendly and community-focused"
```

Additional CLI options:

- `--no-review`: Skip the Quality Review Agent pass.
- `--json`: Output the full `CampaignResult` JSON contract.

### Web UI Mode (FastAPI / Vercel)

Run locally with Uvicorn:

```bash
uvicorn src.web:app --reload
```

Open `http://127.0.0.1:8000` in your browser. The web dashboard supports both **Live Campaign** (using `GOOGLE_API_KEY`) and **Offline Demo Preview** (`POST /api/demo`). Vercel serverless routing is configured via [`api/index.py`](api/index.py) and [`vercel.json`](vercel.json).

---

## Testing & Linting

Normal tests use deterministic mocks (`ScriptedMarketingLlm` and mocked search tools) and require **no** API key or internet access:

```bash
pytest -q -m "not integration"
```

Linting:

```bash
flake8 src api tests main.py --max-line-length=105 --ignore=E501,W503
```

Optional live integration smoke test (requires a valid `GOOGLE_API_KEY`):

```bash
pytest -q -m integration
```

---

## Example Fictional Request & Output Structure

**Request:**

```text
Promote a neighborhood bakery's new seasonal whole-grain loaf on LinkedIn and Email to encourage weekend store visits.
```

**Output structure (abbreviated sample):**

```json
{
  "status": "completed",
  "campaign_request": {
    "product_or_service": "Seasonal whole-grain loaf",
    "channels": ["linkedin", "email"]
  },
  "research_report": {
    "status": "success",
    "findings": [
      {
        "finding": "Local shoppers prioritize fresh daily baking and transparent grain sourcing.",
        "type": "audience_need",
        "confidence": "high",
        "source_urls": ["https://example.org/bakery-trends"]
      }
    ]
  },
  "strategy_brief": {
    "campaign_name": "Warm Whole-Grain Morning",
    "channels": ["linkedin", "email"],
    "call_to_action": "Visit the bakery this Saturday morning for a fresh loaf."
  },
  "generated_content": {
    "status": "draft",
    "drafts": [
      {
        "channel": "linkedin",
        "title_or_subject": "Seasonal Whole-Grain Loaf",
        "body": "...",
        "call_to_action": "Stop by Saturday morning."
      }
    ]
  },
  "quality_review": {
    "status": "pass",
    "issues": [],
    "factual_claims_to_verify": ["Confirm Saturday baking schedule"]
  }
}
```

---

## Documentation Index

- [`PROJECT_AUDIT.md`](PROJECT_AUDIT.md) — Repository audit findings and verification status
- [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) — Functional and non-functional requirements
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Multi-agent architecture and ADK state contracts
- [`docs/AGENT_SPECIFICATIONS.md`](docs/AGENT_SPECIFICATIONS.md) — Role instructions and safety constraints
- [`docs/OUTPUT_SCHEMA.md`](docs/OUTPUT_SCHEMA.md) — JSON output schemas
- [`docs/SETUP.md`](docs/SETUP.md) — Local setup guide
- [`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md) — Environment variables and secret handling
- [`docs/TESTING.md`](docs/TESTING.md) — Deterministic and integration testing strategy
- [`docs/SECURITY_AND_PRIVACY.md`](docs/SECURITY_AND_PRIVACY.md) — Security, privacy, and responsible marketing rules
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Deployment checklist
- [`docs/DEMO_AND_EVALUATION.md`](docs/DEMO_AND_EVALUATION.md) — Capstone demo and evaluation rubric

---

## Limitations & Future Work

- **Human approval required:** All generated copy is labeled as `draft` and requires human factual/compliance verification before publication.
- **No automatic publishing:** Social media posting and email sending are intentionally out of scope.
- **Search & model variability:** Live research quality depends on Google Search availability, quota, and external source freshness.
- **Future enhancements:** Optional web UI (e.g., Streamlit/FastAPI), persistent campaign database, and authorized publishing integrations.
