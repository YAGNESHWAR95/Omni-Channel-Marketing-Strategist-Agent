# Deployment Guide

## Supported Entry Points
- **Streamlit Web App (Primary):** `streamlit run app.py`
- **CLI:** `python main.py`
- **FastAPI Web UI / API:** `uvicorn src.web:app --host 0.0.0.0 --port 8000`
- **Vercel Serverless Entrypoint:** `api/index.py` with `vercel.json` routing

## Before deployment
- Confirm a clean deterministic test run (`pytest -q -m "not integration"`).
- Confirm linting passes (`flake8 src api tests main.py app.py --max-line-length=105 --ignore=E501,W503`).
- Confirm supported Python runtime (3.12).
- Configure `GOOGLE_API_KEY` (and `TAVILY_API_KEY` for live search) in your hosting provider's secrets/environment variables (never commit `.env` or `.streamlit/secrets.toml`).
- Confirm outbound HTTPS access to Google Gemini and Tavily Search services.
- Confirm logs and UI never expose secrets or personal data.

## Streamlit Community Cloud Deployment
1. Verify repository root files: `app.py`, `requirements.txt`, `.streamlit/config.toml`, and `.gitignore` (which excludes `.env` and `.streamlit/secrets.toml`).
2. In Streamlit Community Cloud (**Create app**), select the repository, branch (`main`), and entrypoint `app.py`.
3. In **Advanced settings -> Secrets**, configure:
   ```toml
   GOOGLE_API_KEY = "replace_with_your_own_key"
   TAVILY_API_KEY = "replace_with_your_tavily_key"
   ```
4. `src/config.py` reads credentials from environment variables (`.env`) first and falls back cleanly to `st.secrets` in Streamlit Community Cloud.
5. Even without live API keys, the Streamlit **Offline Demo Preview** mode lets reviewers test the full LangGraph UI flow safely.

## Vercel Deployment (FastAPI Alternative)
1. Ensure `api/index.py`, `vercel.json`, `.vercelignore`, and `requirements.txt` are present.
2. Set `GOOGLE_API_KEY` (and `TAVILY_API_KEY` for live search) in Vercel Project Settings -> Environment Variables for live campaign runs.
3. Without `GOOGLE_API_KEY`, `/api/demo` and `/api/health` remain functional while `/api/campaign` returns HTTP 503.

## Deployment checklist
- [x] Dependencies install from `requirements.txt`.
- [x] Start commands (`streamlit run app.py`, `main.py`, `src.web:app`, `api/index.py`) are verified.
- [ ] `GOOGLE_API_KEY` and `TAVILY_API_KEY` configured in host secrets for live runs.
- [x] External API failures and missing credentials are handled gracefully.
- [x] Logs and UI redact secret patterns.
- [x] Human approval remains required before external publishing.
