# Testing Strategy

## Test layers

### Unit tests
- Input validation and normalization.
- Research-result parsing.
- Strategy brief validation.
- Generated content validation.
- Review result validation.
- Error handling for missing or malformed data.

### Orchestration tests
- Research runs before strategy.
- Strategy receives research output.
- Generator receives strategy brief.
- Review receives generated drafts if implemented.
- State keys/output contracts are populated as expected.

### Integration tests
- Use real Gemini and Tavily services only when credentials are available.
- Mark them separately (for example, `integration`).
- Do not make normal CI depend on quota, internet, or a live model.

## Required test cases
1. Valid campaign request.
2. Missing required campaign field.
3. Missing API credential.
4. Search returns no results.
5. Search tool raises an exception.
6. Research output has no source URLs.
7. Strategist returns malformed JSON.
8. Generator receives an empty brief.
9. Review requests a revision.
10. Revision limit is reached.
11. One channel requested; no unrequested channel is generated.
12. No secrets appear in captured logs.

## Commands
```bash
pytest -q -m "not integration"
pytest -q tests/test_agents.py tests/test_workflow.py tests/test_streamlit_app.py
```
Use the test paths that actually exist. Add coverage reporting only if the dependency is configured.

## Definition of done
- All deterministic unit tests pass.
- Tests run without live Google credentials.
- Integration tests are clearly separated.
- CI uses the documented Python version and dependency installation.
- Failures are reproducible and explained.
