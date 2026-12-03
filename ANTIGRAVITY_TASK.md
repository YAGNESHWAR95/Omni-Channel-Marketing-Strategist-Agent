# MASTER TASK FOR GOOGLE ANTIGRAVITY

You are working inside the existing repository:
`https://github.com/YAGNESHWAR95/Omni-Channel-Marketing-Strategist-Agent`

Your task is to make this existing project stable, complete, testable, and well documented as an **Omni-Channel Marketing Strategist multi-agent AI application using Google ADK**.

## Critical instructions
1. Do not assume the documentation describes the current implementation. Inspect the entire repository first.
2. Do not delete working code or rewrite the project from scratch without proving it is necessary.
3. Preserve the existing architecture and public interfaces where possible.
4. Do not invent successful test results, features, source citations, or deployment status.
5. Do not hardcode API keys. Never print secrets.
6. Use the ADK API that matches the dependency version in this repository. Verify imports and constructor signatures.
7. Make small, testable changes. After each logical change, run relevant tests.
8. If a requirement cannot be completed safely or within scope, document it as a limitation.

## Step A — Audit
- Inspect every file in `src/`, `tests/`, `.github/workflows/`, `main.py`, `requirements.txt`, `environment.yml`, `pytest.ini`, and README.
- Check git status before edits.
- Determine Python and Google ADK versions.
- Run baseline tests and record exact failures.
- Trace how the root agent is constructed and invoked.
- Verify how outputs move between agents.
- Identify all environment variables and external services.

## Step B — Implement the core workflow
Ensure the actual application performs:
1. Campaign request validation.
2. Market research using the configured Google Search tool.
3. Strategy brief generation based on research.
4. Platform-specific content generation based on the brief.
5. Final response containing outputs, source links, assumptions, and limitations.

Use explicit ADK session/state/output-key mechanisms supported by the installed version. Do not rely on unconnected local variables or vague prompt references to transfer agent outputs.

## Step C — Structured outputs
Implement and validate the logical contracts in `docs/OUTPUT_SCHEMA.md`.
- Research report: findings, evidence, source URLs, limitations.
- Strategy brief: objective, audience, positioning, key message, channels, CTA, metrics, assumptions.
- Generated content: separate drafts per requested channel.
- Review result if a review agent is implemented.

If the existing ADK version supports structured output configuration, use it appropriately. Otherwise parse and validate at a clear boundary. Handle malformed output without crashing or silently inventing data.

## Step D — Agent quality
Use `docs/AGENT_SPECIFICATIONS.md`.
- Researcher must not fabricate trends, statistics, sources, or competitor claims.
- Strategist must use research and identify assumptions.
- Generator must only generate requested channels and use the brief.
- Optional reviewer should assess factual support, tone, clarity, CTA, and platform fit.
- If implementing a revision loop, cap attempts at one or two and retain review warnings.

## Step E — Reliability and security
- Validate required environment variables at startup.
- Give clear missing-credential errors.
- Handle empty search results, tool exceptions, model errors, timeouts, and malformed data.
- Do not log credentials or sensitive campaign data.
- Ensure `.gitignore` excludes `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, and generated artifacts as appropriate.
- Add `.env.example` with placeholders only.
- Never publish content or send emails automatically.

## Step F — Tests
Create deterministic tests with mocked model/search dependencies. Normal unit tests must not require a live API key or internet.
Test:
- Input validation.
- Each output schema.
- Agent handoff and sequence.
- Missing credentials.
- Empty research.
- Search exceptions.
- Invalid JSON.
- Requested channel filtering.
- Review/revision limit if implemented.

Run `pytest -q` and fix root causes. Do not weaken or delete tests just to make CI green.

## Step G — CI
Inspect `.github/workflows/`. Ensure CI:
- Uses a supported Python version.
- Installs the committed dependencies.
- Runs deterministic tests.
- Uses repository secrets only when a separate live integration test truly requires them.
- Does not echo secrets.

## Step H — Documentation
Use the documentation files in `docs/` and update the root README so it accurately describes:
- Problem and solution.
- Features actually implemented.
- Architecture.
- Prerequisites and setup.
- Environment variables.
- Run commands.
- Test commands.
- Example request and output.
- Limitations and future work.

## Step I — Final verification report
At completion, provide:
1. Files inspected.
2. Files changed/created.
3. Features implemented.
4. Exact setup and run commands.
5. Exact test command and real result.
6. CI status if verified.
7. Known limitations.
8. Any manual steps still required.

## Definition of done
The project is complete for the deadline only when the core three-agent flow runs end-to-end, data handoff is verified, outputs are validated, secrets are protected, deterministic tests pass, and documentation matches the real code.

Start with the audit. Do not start by generating new features.
