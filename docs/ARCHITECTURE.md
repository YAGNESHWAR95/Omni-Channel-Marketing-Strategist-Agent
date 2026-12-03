# System Architecture

## 1. High-level flow

```text
Campaign Request
      |
      v
Input validation / normalization
      |
      v
Sequential Orchestrator
      |
      +--> Market Research Agent --> Research Report + Sources
                                      |
                                      v
                              Content Strategist Agent
                                      |
                                      v
                                Strategy Brief
                                      |
                                      v
                              Content Generator Agent
                                      |
                                      v
                                Channel Drafts
                                      |
                                      v
                              Quality Review Agent
                                      |
                         pass / bounded revision
                                      |
                                      v
                         Final result + warnings
```

The implementation uses **LangChain** (`create_agent`, `ChatGoogleGenerativeAI`, `@tool`, `ToolErrorMiddleware`) and **LangGraph** (`StateGraph(CampaignGraphState)`) supported by the packages pinned in `requirements.txt`.

## 2. Component responsibilities

### Entry point
- Parse user input or CLI/API arguments.
- Load configuration.
- Validate required settings.
- Compile and invoke the LangGraph `StateGraph` (`run_campaign` / `run_campaign_sync`).
- Render the result and handle top-level exceptions.

### Orchestrator (`src/graph/workflow.py`)
- Own the LangGraph `StateGraph(CampaignGraphState)` workflow.
- Pass campaign context and prior outputs explicitly through `CampaignGraphState` keys.
- Avoid hidden reliance on Python globals.
- Apply timeouts and bounded conditional revision routing (`route_after_reviewer`).

### Market Research Agent
- Research only the supplied campaign topic and market.
- Return source-backed findings.
- Mark missing evidence and uncertainty.

### Content Strategist Agent
- Consume campaign input and research report.
- Return one valid strategy brief.
- Do not invent facts absent from the input or research.

### Content Generator Agent
- Consume the approved brief.
- Generate only requested channel formats.
- Keep each channel draft separate.

### Review Agent (optional but recommended)
- Check the generated drafts against the brief and quality checklist.
- Return structured pass/fail findings and actionable revision notes.
- Do not alter factual research or fabricate evidence.

## 3. Data flow contract
Use stable, documented keys. Suggested logical names:
- `campaign_request`
- `research_report`
- `strategy_brief`
- `generated_content`
- `quality_review`
- `final_result`

State is shared explicitly across LangGraph nodes via `CampaignGraphState` (`TypedDict` in `src/graph/state.py`).

## 4. Repository module layout

```text
Omni-Channel-Marketing-Strategist-Agent/
├── app.py
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── .streamlit/
│   └── config.toml
├── src/
│   ├── agents/
│   │   ├── common.py
│   │   ├── research_agent.py
│   │   ├── strategist_agent.py
│   │   ├── generator_agent.py
│   │   └── reviewer_agent.py
│   ├── graph/
│   │   ├── state.py
│   │   └── workflow.py
│   ├── schemas/
│   │   └── campaign.py
│   ├── tools/
│   │   └── search.py
│   ├── config/
│   │   └── settings.py
│   ├── validation.py
│   └── web.py
├── tests/
│   ├── test_agents.py
│   ├── test_workflow.py
│   ├── test_streamlit_app.py
│   ├── test_validation.py
│   └── test_web.py
└── docs/
    ├── ARCHITECTURE.md
    ├── REQUIREMENTS.md
    ├── SETUP.md
    └── DEPLOYMENT.md
```

## 5. External dependencies
- LangChain, LangGraph, and `langchain-google-genai` (`ChatGoogleGenerativeAI`).
- Tavily Search (`langchain-tavily` / `tavily-python`) wrapped in `tavily_search`.
- Streamlit, FastAPI, Uvicorn, Pydantic v2, Python-dotenv, Pytest, Flake8.
- Google Gemini API key (`GOOGLE_API_KEY`) and optional Tavily API key (`TAVILY_API_KEY`).

## 6. Failure boundaries
A failure in research must not be presented as successful research. A failed review must not be reported as approved. Keep the last valid stage output and return a clear partial-result status where appropriate.
