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

The implementation should use the Google ADK constructs supported by the version pinned in the project. Do not copy imports from tutorials without checking installed package APIs.

## 2. Component responsibilities

### Entry point
- Parse user input or CLI arguments.
- Load configuration.
- Validate required settings.
- Create/run the ADK runner and session using the supported API.
- Render the result and handle top-level exceptions.

### Orchestrator
- Own the ordered workflow.
- Pass campaign context and prior outputs explicitly through supported ADK session state/output keys.
- Avoid hidden reliance on Python globals.
- Apply timeouts and bounded retry/review behavior.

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

Adapt these to actual ADK state/output-key mechanisms. Do not assume that a variable named in an agent instruction is automatically shared between agents.

## 4. Suggested module layout
Preserve the current project structure where practical. A possible target is:

```text
.
├── main.py
├── src/
│   ├── agents/
│   │   ├── research_agent.py
│   │   ├── strategist_agent.py
│   │   ├── generator_agent.py
│   │   └── review_agent.py
│   ├── config/
│   │   └── settings.py
│   ├── schemas/
│   │   └── campaign.py
│   └── utils/
│       └── validation.py
├── tests/
├── docs/
├── .github/workflows/
├── .env.example
├── .gitignore
├── requirements.txt
├── environment.yml
└── pytest.ini
```

This is a recommendation, not a requirement to restructure everything. Prefer minimal changes if the current layout is already coherent.

## 5. External dependencies
- Google ADK and its model provider.
- Google Search tool as supported by the installed ADK version.
- Python runtime and dependencies.
- Google API credential with only required access.

## 6. Failure boundaries
A failure in research must not be presented as successful research. A failed review must not be reported as approved. Keep the last valid stage output and return a clear partial-result status where appropriate.
