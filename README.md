# IntelliScan

IntelliScan is an open-source, AI-assisted DevSecOps assistant that sits between a SAST scanner ([Semgrep](https://semgrep.dev)) and the developer. It filters false positives using a swappable LLM provider, explains its verdicts, and generates closed-loop validated patches.

> **Current Status (Release R1 Core & CLI Complete):** All Release 1 (R1) core modules (`models.py`, `scanner/`, `context/`, `llm/`, `triage/`, `report/`, `eval/`) and the Typer CLI (`intelliscan scan`, `intelliscan evaluate`) are implemented and verified with offline unit/integration tests.

## Release Roadmap

- **Release 1 (R1 - Must / Implemented):** Core triage engine, AST context extractor, cached/retry-enabled LLM provider, JSON reporting, Typer CLI, and dual-view ground-truth evaluation.
- **Release 2 (R2 - Should):** Interactive CLI triage review (`intelliscan review`), automated patch synthesis, syntax check + re-scan validation, and safe git branch patch management.
- **Release 3 (R3 - Could):** Remote Git repository adapter (clone to temp dir), Streamlit visual dashboard, and cross-platform verification.

## Repository Layout

```text
intelliscan/
├── src/intelliscan/
│   ├── core/
│   │   ├── models.py      # Immutable Pydantic domain models (Verdict, Finding, ScanReport)
│   │   ├── scanner/       # SastScanner interface, SemgrepScanner CLI, JSON parser
│   │   ├── context/       # Python AST enclosing-function & +-15-line window extractor
│   │   ├── llm/           # Swappable LLMProvider, Gemini adapter, retry & disk cache
│   │   ├── triage/        # Prompt builder (<untrusted_code_to_analyze>) & TriageEngine
│   │   ├── report/        # ScanReport JSON builder & Zero Silent Drops validation
│   │   └── eval/          # Dual-view evaluation metrics & baseline comparison
│   ├── cli/               # Typer CLI (intelliscan scan, evaluate, version)
│   └── dashboard/         # Streamlit dashboard (planned, R3)
├── docs/                  # Specifications, ADRs, labeling guidelines & learning log
├── results/               # Baseline scan outputs (PyGoat Semgrep findings)
├── tests/                 # Unit, integration, core-isolation & CLI test suites
└── pyproject.toml         # Packaging configuration and dependencies
```

## Setup & CLI Usage (Windows PowerShell)

```powershell
# 1. Create and activate a Python 3.11+ virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install package in editable development mode (registers `intelliscan` CLI)
pip install -e .

# 3. Configure environment secrets
Copy-Item .env.example .env
# Edit .env and insert your GEMINI_API_KEY

# 4. Run a scan and evaluate against ground truth
intelliscan scan C:\dev\targets\pygoat --output results\scan_report.json
intelliscan evaluate --report results\scan_report.json --ground-truth tests\data\ground_truth.json --output results\eval_report.json
```

## Key Documentation

- [Software Requirements Specification (SRS)](docs/SRS.md)
- [System Architecture & Design](docs/design.md)
- [Architectural Decision Records (ADRs)](docs/adr/)
- [Ground-Truth Labeling Guidelines](docs/labeling-guidelines.md)
- [Research Notes](docs/research-notes.md)
- [Learning Log & Viva Prep](docs/learning-log.md)
