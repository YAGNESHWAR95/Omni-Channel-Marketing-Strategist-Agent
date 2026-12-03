# Omni-Channel Marketing Strategist Agent

An AI-powered multi-agent marketing assistant built with **LangChain**, **LangGraph**, **Google Gemini**, **Tavily Search**, **Streamlit**, and **Pydantic** that transforms a campaign goal into source-backed market research, a structured strategy brief, channel-specific content drafts, and a bounded quality review.

<p align="center">
  <img src="omini%20marketing%20agent.png" alt="Omni-Channel Marketing Strategist Agent Architecture" width="700"/>
</p>

---

## Problem Statement

Small businesses and independent creators struggle to maintain a consistent, research-backed omni-channel presence because competitive research, campaign planning, and platform-specific copywriting require significant time and specialized skills.

## Solution

This project implements a deterministic, schema-validated multi-agent pipeline using **LangChain** (`create_agent` + `ChatGoogleGenerativeAI`) and **LangGraph** (`StateGraph` with explicit shared `CampaignGraphState`):

1. **Market Research Agent (`Market_Research_Agent`)**
   - Implemented independently via LangChain `create_agent` with the `tavily_search` tool (`langchain-tavily`) and `ToolErrorMiddleware`.
   - Outputs a Pydantic-validated `ResearchReport` with source URLs, confidence levels, and explicit limitations instead of fabricated claims.
2. **Content Strategist Agent (`Content_Strategist_Agent`)**
   - Reads the validated `campaign_request` and `research_report` from LangGraph shared state (`CampaignGraphState`).
   - Produces a structured `StrategyBrief` (objective, audience, positioning, key message, keywords, requested channels, CTA, success metrics, content plan, assumptions, and claims to verify) and validates it via the `save_content_brief_to_state` LangChain tool.
3. **Content Generator Agent (`Content_Generator_Agent`)**
   - Reads `strategy_brief` (and any `quality_review` feedback during revision cycles) from LangGraph shared state.
   - Generates separate `draft` entries **only** for requested channels (`linkedin`, `x`, `blog`, `email`).
4. **Quality Reviewer Agent (`Quality_Reviewer_Agent`) + Bounded LangGraph Revision Loop**
   - Evaluates generated drafts for brief alignment, channel fit, factual support, CTA clarity, and compliance flags.
   - Uses conditional LangGraph routing (`route_after_reviewer`) for up to `MAX_REVIEW_REVISIONS` (2) bounded revision passes back to `content_generator`; if issues remain after the limit, escalates status to `human_review` with preserved review history.

---

## Architecture & Shared State Flow

```text
User Campaign Request (CLI / FastAPI / dict / string)
        │
        ▼
parse_campaign_request() + validate_credentials()
        │
        ▼
LangGraph StateGraph (CampaignGraphState)
  ├── 1. market_research      (Market_Research_Agent + TavilySearch) ──► state["research_report"]
  ├── 2. content_strategist   (Content_Strategist_Agent + SaveBrief) ──► state["strategy_brief"]
  ├── 3. content_generator    (Content_Generator_Agent)              ──► state["generated_content"]
  └── 4. quality_reviewer     (Quality_Reviewer_Agent)               ──► state["quality_review"]
            ▲                              │
            └─── status == "revise" && revision_count < max_revisions ──┘
        │
        ▼
CampaignResult (structured JSON + readable summary, sources, assumptions, warnings)
```

---

## Prerequisites

- **Python:** 3.10 or newer (CI tested on Python 3.12)
- **Google API Key:** Gemini Developer API key (`GOOGLE_API_KEY`) for live Gemini calls
- **Tavily API Key (recommended for live search):** `TAVILY_API_KEY` for live Tavily web search (if omitted, `tavily_search` returns a structured `"unavailable"` response and the pipeline degrades gracefully with warnings)
- **Internet access:** Required for dependency installation and live Gemini/Tavily calls (unit and orchestration tests run fully offline using mocked `BaseChatModel` and `@tool`)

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

Copy `.env.example` to `.env` and set your API keys (never commit `.env`):

```dotenv
GOOGLE_API_KEY=replace_with_your_own_key
# TAVILY_API_KEY=replace_with_your_tavily_key
# Optional overrides:
# GEMINI_MODEL=gemini-3.5-flash-lite
# REQUEST_TIMEOUT_SECONDS=120
```

---

## Running the Application

### Streamlit Web Application (Recommended)

Run the Streamlit dashboard locally:

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser. Features include:
- **Campaign Input Form:** Business/product name, objective, target audience, market/location, brand tone, and platform selection (`linkedin`, `x`, `blog`, `email`).
- **Live LangGraph Progress:** Streams execution progress across Market Research, Content Strategist, Content Generator, and Quality Reviewer nodes.
- **Tabbed Results Dashboard:** Displays Market Research & Source URLs, Audience Analysis, Marketing Strategy & Campaign Plan, Channel Content (strictly filtered to selected platforms), Quality Review & Improvement Suggestions, and **Download Campaign as Markdown**.
- **Execution Modes:** Supports **Live Campaign (Gemini + Tavily)** via `.env` or `st.secrets`, and **Offline Demo Preview** without external credentials.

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

- `--no-review`: Skip the Quality Reviewer Agent pass.
- `--json`: Output the full `CampaignResult` JSON contract.

### FastAPI Web UI Mode (Alternative / Vercel)

Run locally with Uvicorn:

```bash
uvicorn src.web:app --reload
```

Open `http://127.0.0.1:8000` in your browser. The FastAPI dashboard supports both **Live Campaign** (using `GOOGLE_API_KEY` and `TAVILY_API_KEY`) and **Offline Demo Preview** (`POST /api/demo`). Vercel serverless routing is configured via [`api/index.py`](api/index.py) and [`vercel.json`](vercel.json).

---

## Deploying to Streamlit Community Cloud

1. Push the repository (including `app.py`, `requirements.txt`, and `.streamlit/config.toml`) to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io) and create a new app pointing to `YAGNESHWAR95/Omni-Channel-Marketing-Strategist-Agent`, branch `main`, and main file path `app.py`.
3. Under **App settings -> Secrets**, add your credentials in TOML format (never commit `.streamlit/secrets.toml`):
   ```toml
   GOOGLE_API_KEY = "your_google_api_key"
   TAVILY_API_KEY = "your_tavily_api_key"
   ```
4. Deploy. `src/config.py` automatically reads credentials from `st.secrets` in Streamlit Community Cloud and `.env` locally.

---

## Testing & Linting

Normal tests use deterministic mocks (`ScriptedMarketingChatModel`, mocked LangChain tools, and `streamlit.testing.v1.AppTest`) and require **no** API key or internet access:

```bash
pytest -q -m "not integration"
```

Linting:

```bash
flake8 src api tests main.py app.py --max-line-length=105 --ignore=E501,W503
```

Optional live integration smoke test (requires a valid `GOOGLE_API_KEY`, and optionally `TAVILY_API_KEY`):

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

- [`PROJECT_AUDIT.md`](PROJECT_AUDIT.md) — Repository audit and LangChain/LangGraph migration report
- [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) — Functional and non-functional requirements
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Multi-agent LangChain/LangGraph architecture and shared state contracts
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
- **Search & model variability:** Live research quality depends on Tavily Search availability/API key, quota, and external source freshness.
- **Future enhancements:** Persistent campaign database, campaign history comparison, and authorized publishing integrations.
