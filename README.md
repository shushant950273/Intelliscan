# IntelliScan

IntelliScan is an open-source, AI-assisted DevSecOps assistant that sits between a SAST scanner ([Semgrep](https://semgrep.dev)) and the developer. It filters false positives using a swappable LLM provider, explains its verdicts, and generates closed-loop validated patches.

> **Current Status (Release R1 in Progress):** Phase 1 design, SRS, research notes, and labeling guidelines are complete. In Phase 2 (R1), Step 5a is implemented and verified (`core/models.py` and `core/scanner/semgrep_parser.py` with `pytest` and `ruff check`).

## Release Roadmap

- **Release 1 (R1 - Must / In Progress):** Core triage engine, AST context extractor, cached/retry-enabled LLM provider, JSON reporting, and ground-truth evaluation (PyGoat benchmark).
- **Release 2 (R2 - Should):** Interactive CLI triage review (`intelliscan review`), automated patch synthesis, syntax check + re-scan validation, and safe git branch patch management.
- **Release 3 (R3 - Could):** Remote Git repository adapter (clone to temp dir), Streamlit visual dashboard, and cross-platform verification.

## Repository Layout

```text
intelliscan/
├── src/intelliscan/       # Source package
│   ├── core/models.py     # Immutable Pydantic domain models (Verdict, Finding, ScanReport)
│   ├── core/scanner/      # Semgrep JSON parser (deterministic IDs, Windows path normalization)
│   ├── cli/               # Typer CLI (planned)
│   └── dashboard/         # Streamlit dashboard (planned, R3)
├── docs/                  # Project specifications, architecture, and logs
│   ├── adr/               # Architectural Decision Records (ADRs 0001-0004)
│   ├── SRS.md             # Software Requirements Specification (v0.9)
│   ├── design.md          # Architecture, sequence diagrams & module design
│   ├── labeling-guidelines.md # Ground-truth evaluation protocol (EV-01)
│   ├── research-notes.md  # Literature review & benchmark analysis
│   └── learning-log.md    # Sprint logs, Hinglish viva prep & lessons learned
├── results/               # Baseline scan outputs (PyGoat Semgrep findings)
├── tests/                 # Unit, integration, and evaluation test suites
└── pyproject.toml         # Packaging configuration and dependencies
```

## Setup (Windows PowerShell)

```powershell
# 1. Create and activate a Python 3.11+ virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install package in editable development mode
pip install -e .

# 3. Configure environment secrets
Copy-Item .env.example .env
# Edit .env and insert your GEMINI_API_KEY
```

## Key Documentation

- [Software Requirements Specification (SRS)](docs/SRS.md)
- [System Architecture & Design](docs/design.md)
- [Architectural Decision Records (ADRs)](docs/adr/)
- [Ground-Truth Labeling Guidelines](docs/labeling-guidelines.md)
- [Research Notes](docs/research-notes.md)
- [Learning Log & Viva Prep](docs/learning-log.md)
