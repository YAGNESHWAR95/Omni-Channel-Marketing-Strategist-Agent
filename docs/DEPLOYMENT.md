# Deployment Guide

## Supported Entry Points
- **CLI:** `python main.py`
- **Web UI / API (FastAPI):** `uvicorn src.web:app --host 0.0.0.0 --port 8000`
- **Vercel Serverless Entrypoint:** `api/index.py` with `vercel.json` routing

## Before deployment
- Confirm a clean deterministic test run (`pytest -q -m "not integration"`).
- Confirm linting passes (`flake8 src api tests main.py --max-line-length=105 --ignore=E501,W503`).
- Confirm supported Python runtime (3.12).
- Configure `GOOGLE_API_KEY` in the hosting provider's encrypted Environment Variables (never commit `.env` or secrets to Git).
- Confirm outbound HTTPS access to Google Gemini / Search services.
- Confirm logs do not expose secrets or personal data.

## Vercel Deployment
1. Ensure `api/index.py`, `vercel.json`, `.vercelignore`, and `requirements.txt` are present.
2. Set `GOOGLE_API_KEY` in Vercel Project Settings -> Environment Variables for live campaign runs.
3. Without `GOOGLE_API_KEY`, the deployed UI remains functional for **Offline Demo Preview** (`/api/demo`) and health checks (`/api/health`), while `/api/campaign` returns HTTP 503 with a clear configuration message.

## Deployment checklist
- [x] Dependencies install from `requirements.txt`.
- [x] Start commands (`main.py`, `src.web:app`, `api/index.py`) are verified.
- [ ] `GOOGLE_API_KEY` configured in host environment variables for live runs.
- [x] External API failures and missing credentials are handled gracefully.
- [x] Logs redact secret patterns.
- [x] Human approval remains required before external publishing.
