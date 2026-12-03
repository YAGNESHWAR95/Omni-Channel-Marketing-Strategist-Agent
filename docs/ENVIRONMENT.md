# Environment Configuration

## Rules
- Never put credentials directly in Python source, Markdown, screenshots, test fixtures, or committed workflow files.
- Keep `.env` and `.streamlit/secrets.toml` local and excluded via `.gitignore`.
- Commit `.env.example` containing variable names and safe placeholders only.
- In GitHub Actions, configure secrets under repository **Settings -> Secrets and variables -> Actions** only if running live integration checks.
- If a credential was ever committed, revoke and rotate it immediately.

## Variables read by the application (`src/config/settings.py`)

```dotenv
# Required for live Gemini execution
GOOGLE_API_KEY=replace_with_your_own_key

# Recommended for live Tavily web search
# TAVILY_API_KEY=replace_with_your_tavily_key

# Optional model override (defaults to gemini-3.5-flash-lite)
# GEMINI_MODEL=gemini-3.5-flash-lite

# Optional workflow timeout in seconds (defaults to 120)
# REQUEST_TIMEOUT_SECONDS=120
```

## GitHub Actions
Deterministic unit and orchestration tests run with mocked LangChain `BaseChatModel` and mocked tools, so standard CI does not require `GOOGLE_API_KEY` or `TAVILY_API_KEY`. If a separate live integration workflow is added, pass `${{ secrets.GOOGLE_API_KEY }}` and `${{ secrets.TAVILY_API_KEY }}` only to that job and never echo secrets.

## Startup validation behavior
1. `.env` is loaded safely without raising during module import.
2. `src/config.py` reads environment variables first and falls back to Streamlit `st.secrets` when running in Streamlit deployment.
3. `validate_credentials()` checks that `GOOGLE_API_KEY` is present and not a placeholder value.
4. Missing credentials produce a clear `ConfigurationError` message without exposing stack traces or secret values.
5. `SecretRedactingFilter` and `redact_secrets()` strip credential patterns from logs, errors, and UI alerts.
