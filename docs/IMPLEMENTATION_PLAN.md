# Implementation Plan — Deadline-First

## Phase 0: Protect the working project (first)
- Create a new branch, e.g. `docs-and-stability`.
- Check `git status` and preserve uncommitted work.
- Do not overwrite files before reading them.
- Record baseline test results.

## Phase 1: Audit and run
- Inspect all source, tests, workflow, requirements, README, and environment files.
- Confirm Python version and ADK version.
- Install dependencies in a clean virtual environment.
- Run `pytest -q`.
- Run the application with a small sample request.
- Record exact errors and reproduce them.

## Phase 2: Fix core pipeline
Priority order:
1. Correct imports and ADK API usage for pinned version.
2. Ensure orchestrator invokes agents in the correct order.
3. Ensure output/state handoff is explicit and tested.
4. Ensure strategist receives research, generator receives brief.
5. Validate outputs against schemas.
6. Add actionable missing-credential and external-service errors.

## Phase 3: Quality and tests
- Unit test each agent's prompt/configuration and parsing boundaries.
- Mock Google Search/model calls in unit tests.
- Add one orchestrator test proving order and state handoff.
- Add tests for missing key, empty research, malformed JSON, and service failure.
- Add optional live integration test separately; never require live credentials for ordinary CI.

## Phase 4: Documentation and CI
- Update README to match verified implementation.
- Add `.env.example` with placeholders only.
- Confirm `.gitignore` excludes `.env`, virtual environments, caches, and generated secrets.
- Ensure GitHub Actions installs dependencies and runs tests.
- Add a sample output with fictional/sample data clearly labelled.

## Phase 5: Final verification
Run:
```bash
python --version
pip check
pytest -q
python main.py
git status --short
```
Adapt the app command if the real entry point differs.

## Deadline priority
**Must have:** app starts, core three-agent flow works, credentials handled safely, tests pass, README/setup accurate.

**Should have:** output validation, error handling, source links, useful demo, CI passing.

**Could have:** review agent, bounded refinement loop, content calendar, richer UI, persistent campaign history.

Do not sacrifice a working core pipeline to add optional features. A small verified project is better than a large untested one.
