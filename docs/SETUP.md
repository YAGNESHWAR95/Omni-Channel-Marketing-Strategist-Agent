# Local Setup and Execution

## Prerequisites
- Supported Python version as declared by the project and its dependency constraints.
- Git.
- Google API credential required by the configured Google model/search services.
- Internet access for dependency installation and live research.

## 1. Clone
```bash
git clone https://github.com/YAGNESHWAR95/Omni-Channel-Marketing-Strategist-Agent.git
cd Omni-Channel-Marketing-Strategist-Agent
```

## 2. Create a virtual environment

Windows PowerShell:
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

macOS/Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

## 3. Install dependencies
Review `requirements.txt` first, then:
```bash
pip install -r requirements.txt
```
If the repository documents Conda as its supported route, use `environment.yml` instead. Avoid mixing environments.

## 4. Configure credentials
Follow `ENVIRONMENT.md`. Copy `.env.example` to `.env` if the application uses dotenv. Never commit `.env`.

## 5. Run
Inspect `main.py` and README for the actual invocation. The expected starting command is:
```bash
python main.py
```
If the project exposes an ADK CLI or web interface, document the exact command discovered in source code rather than guessing.

## 6. Test
```bash
pytest -q
```

## Troubleshooting
- **Missing API key:** verify `.env` location, variable name, and that dotenv loads before client creation.
- **ImportError:** check the installed package version and imports against that version's documentation.
- **Search tool error:** verify API access, network connectivity, quotas, and supported tool configuration.
- **Malformed output:** validate at the agent boundary and report a structured error.
- **Tests unexpectedly call network:** mock external tools in unit tests; move live tests to a separate marker.
