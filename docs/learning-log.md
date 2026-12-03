# IntelliScan: Learning Log

This log chronicles the step-by-step progress, architectural rationale, simple explanations, and viva defense preparation for the **IntelliScan** project.

---

## Entry 1: Project Skeleton & Architecture Setup

### 1. What Was Built
- Established the official package repository layout under `src/intelliscan/` separated into three isolated layers: `core/`, `cli/`, and `dashboard/`.
- Authored the project constitution in [AGENTS.md](../AGENTS.md), codifying non-negotiable architectural constraints, coding standards, definition of done, and viva-focused engineering workflows.
- Set up standard project hygiene: `.gitignore`, `pyproject.toml`, and initial directory stubs (`docs/`, `tests/`, `scripts/`).

### 2. Why This Design
- **Strict Layer Decoupling**: Rule 1 of AGENTS.md enforces that `core/` must never import from `cli/` or `dashboard/`. Core holds pure DevSecOps domain logic (AST context, triage classification, patch validation). Decoupling UI ensures that interfaces can be completely swapped (e.g., adding a GitHub Action or VS Code extension) without touching core logic.
- **Viva Defensibility**: In a final-year viva, examiners probe architectural separation and modularity. An unentangled core prevents circular dependencies and enables clean unit testing.

### 3. How It Works (Simple Hinglish)
> Humne project ka basic structure banaya jisme teen alag-alag compartments hain: `core/` (jo asli kaam karta hai jaise code parse karna aur LLM se baat karna), `cli/` (terminal user interface), aur `dashboard/` (web visual UI). Rule yeh hai ki `core/` ko bilkul nahi pata hona chahiye ki bahar CLI chal raha hai ya Web UI. Core sirf plain data aur JSON me baat karta hai. Isse hamara code modular banta hai aur viva me explain karna super easy ho jata hai.

### 4. Likely Viva Questions & Answers
- **Q1: `core/` module ko `cli/` aur `dashboard/` se strictly isolated kyun rakha gaya hai?**  
  *Answer*: Separation of Concerns principle ke liye. Agar core UI par depend karega toh headless CI/CD pipelines me run nahi ho payega aur automated unit testing mushkil ho jayegi. Core sirf data process karta hai aur CLI/UI sirf presentation handle karte hain.
- **Q2: Circular dependency se bachne ke liye layout me kya rules hain?**  
  *Answer*: Dependency hierarchy hamesha top-down rehti hai: `cli/` $\rightarrow$ `core/` aur `dashboard/` $\rightarrow$ `core/`. Core kabhi reverse import nahi karta.
- **Q3: `pyproject.toml` ka role kya hai compared to requirements.txt?**  
  *Answer*: Modern Python packaging standards (PEP 517/518/621) ke anusaar `pyproject.toml` project metadata, build systems, dependency specifications, aur tools configuration (jaise `ruff`, `pytest`) ko ek single standard file me centralize karta hai.

---

## Entry 2: Development Environment Setup

### 1. What Was Built
- Initialized a Python virtual environment (`.venv`) on Windows running Python 3.14.
- Installed core dependencies: `typer` (CLI), `streamlit` (dashboard), `google-genai` (official Google GenAI SDK for Gemini), `pydantic` (data validation), `ruff` (linter/formatter), and `pytest` (test framework).
- Configured `.env` template (`.env.example`) for secure local secret management.

### 2. Why This Design
- **Isolated Hermetic Environment**: Isolates third-party packages from the global operating system, preventing version drift.
- **Zero Secrets in Code**: API keys and model configurations are injected strictly at runtime via environment variables (`.env`, which is gitignored).

### 3. How It Works (Simple Hinglish)
> Ek local `.venv` banaya gaya taaki hamare project ki libraries Windows ke main system se alag rahein. Sabhi libraries (`typer`, `google-genai`, `pytest`, `ruff`) install kiye gaye. Humne ek `.env.example` file banayi jo batati hai ki Gemini API key aur model ID kaise configure karni hai, jabki actual `.env` file git me ignore rehti hai taaki koi secret leak na ho.

### 4. Likely Viva Questions & Answers
- **Q1: Virtual environment use karne ka technical benefit kya hai?**  
  *Answer*: Dependency isolation ensure karta hai. Agar system par multiple Python projects alag-alag library versions chahte hain, toh virtual environment ensure karta hai ki IntelliScan ke dependencies bina version conflict ke independently run karein.
- **Q2: Production me API keys manage karne ka standard best practice kya hai?**  
  *Answer*: Secrets ko kabhi git repository me commit nahi kiya jata. Unhe Twelve-Factor App methodology ke anusaar runtime environment variables ya cloud secrets manager se load kiya jata hai.
- **Q3: Ruff ko traditional linters (Flake8, Black, isort) ke upar kyun choose kiya gaya?**  
  *Answer*: Ruff Rust me likha gaya extremely fast linter/formatter hai jo Flake8, Black, aur isort ko replace karta hai, jisse CI aur local linting execution seconds ke fraction me complete ho jati hai.

---

## Entry 3: Smoke Tests (Gemini API & Semgrep SAST)

### 1. What Was Built
- Created `scripts/vuln_sample/app.py` containing sample Python patterns: SQL injection via string concatenation, dangerous `eval()`, and a test credential string.
- Created `scripts/smoke_llm.py` to test the official `google-genai` SDK and verify API connectivity with Gemini.
- Executed Semgrep CLI against the sample application with rule packs `--config p/python --config p/security-audit --config p/secrets --json` and captured the output in `scripts/semgrep_out.json`.

### 2. Why This Design
- **Fail-Fast Validation**: Before building complex pipeline wrappers, smoke tests prove that external components (Semgrep CLI and the LLM API) execute cleanly in the developer's local runtime.
- **Understanding Output Schemas**: Inspecting raw Semgrep output and LLM responses provided the concrete schema definitions required for our Pydantic parser.

### 3. How It Works (Simple Hinglish)
> Humne ek sample code (`app.py`) banaya jisme janboojhkar vulnerable patterns dale. Phir do smoke tests chalaye:
> 1. `smoke_llm.py`: Isne Gemini model ko ek simple prompt bheja aur check kiya ki API key aur SDK properly respond kar rahe hain ya nahi.
> 2. `semgrep scan`: Isne local machine par Semgrep chala kar JSON report (`semgrep_out.json`) produce ki.
> Jab humne `scripts/semgrep_out.json` ko inspect kiya, toh dekha ki us run me `results: []` me 0 findings record hui thi (jo specific prefiltering/ruleset flags ka outcome tha). Isse hume pata chala ki Semgrep ke rule packs aur matching behavior ko carefully specify karna zaroori hai.

### 4. Likely Viva Questions & Answers
- **Q1: Gemini API keys ka naya format kya hai aur authentication me kya common issue dekha gaya?**  
  *Answer*: Google AI Studio ke naye official API keys ka format `AQ.` prefix se shuru hota hai (yeh standard API key hai, OAuth token nahi). Shuru me kuch users ko `401 ACCESS_TOKEN_TYPE_UNSUPPORTED` error dekhne ko mila tha jab client libraries ne naye token headers ko galat parse kiya, aur `503` errors transient server overload ki wajah se aaye the.
- **Q2: Semgrep CLI ka exit code aur JSON structure kaisa hota hai?**  
  *Answer*: Semgrep findings ko top-level `results` array me deliver karta hai. Har finding me `check_id`, `path`, `start`, `end`, aur `extra` (message, severity, metavars) structured milte hain, jise directly parse kiya ja sakta hai.
- **Q3: Smoke testing ka automated pipelines me kya role hota hai?**  
  *Answer*: Smoke testing shallow integration check hoti hai jo ensure karti hai ki underlying environment (binary paths, network access, environment variables) functional hai, taaki downstream complex tests misleading false errors na dein.

---

## Entry 4: Research Phase & Literature Analysis

### 1. What Was Built
- Authored a comprehensive research report in [docs/research-notes.md](research-notes.md) evaluating benchmarks, commercial tools, academic papers, feasibility, and triage metrics.
- Evaluated benchmarks: Confirmed that **OWASP Benchmark Java** is strictly Java-only; **OWASP Benchmark Python** (`BenchmarkPython`) is in early v0.1 stage; and **OWASP PyGoat** contains challenges but lacks per-finding SAST ground-truth labels.
- Analyzed 5 recent academic papers (2024–2026): Xiong & Zhang (arXiv:2601.22952 on LLM agents for SAST FPs), Tencent's study on `BkCheck` (arXiv:2601.18844, accepted to ICSE-SEIP), ZeroFalse (arXiv:2510.02534 on flow contracts), IRIS (arXiv:2405.17238), and APPATCH (arXiv:2408.13597, USENIX Security 2025 on automated patch generation).

### 2. Why This Design
- **Grounded Evidence**: Grounding project requirements in empirical literature avoids unscientific assumptions.
- **Safety Calibration**: Replaced absolute claims like "zero false negatives" with a scientifically accurate **high-recall target, measured and reported; not guaranteed**. The literature clearly shows "suppression bias" as a measured failure mode in LLM triage.
- **D1 Evaluation Fallback**: Because no off-the-shelf Python benchmark maps Semgrep finding IDs to TP/FP labels, we designed a ground-truth fallback using ~50–80 Semgrep findings from PyGoat, labeled blind to AI outputs under pre-written guidelines.

### 3. How It Works (Simple Hinglish)
> Humne internet aur academic research papers me pata kiya ki kya Python ke liye ready-made SAST ground truth dataset available hai. Pata chala ki OWASP Benchmark Java mature hai, par Python benchmark abhi adhoora hai. PyGoat vulnerable app hai par usme Semgrep ke per-finding labels nahi hain. Isliye humne decide kiya ki hum PyGoat ko Semgrep se scan karke ek manual ground truth JSON khud prepare karenge. Academic papers (Tencent BkCheck aur ZeroFalse) se confirm hua ki LLMs 90%+ false positives reduce kar sakte hain, par agar safety bounds na ho toh real vulnerability suppress hone ka risk rehta hai.

### 4. Likely Viva Questions & Answers
- **Q1: Triage filter ke liye Precision aur Recall ka kya formula hai aur trade-off kya hota hai?**  
  *Answer*: Precision $= TP / (TP + FP)$ (retained alerts me kitne real bugs hain) aur Recall $= TP / (TP + FN)$ (real bugs me se kitne preserve hue). Security me Recall sabse critical hota hai kyunki False Negative ($FN$) ka matlab hai ki system ne ek real vulnerability ko safe samajh kar drop kar diya.
- **Q2: Tencent ke industrial study (`BkCheck`) ka main finding kya tha?**  
  *Answer*: Tencent ke 433 real alarms ke empirical study me dekha gaya ki us study ke specific setup me hybrid static analysis + LLM approach ne 94% se 98% false positives eliminate kiye, aur developer ka manual review time (10–20 mins per alarm) kam karke negligible token cost ($0.0011–$0.12) me execute hua. Is result ko general guarantee nahi balki unke specific experimental setup ka outcome samajhna chahiye.
- **Q3: IntelliScan me 3-way triage (`TRUE_POSITIVE`, `FALSE_POSITIVE`, `UNCERTAIN`) binary triage se superior kyun hai?**  
  *Answer*: Binary classifiers borderline findings par guess karte hain, jisse real vulnerabilities suppress ho sakti hain. IntelliScan ambiguity detect hote hi `UNCERTAIN` mark karta hai aur alert ko human triage queue me bhej deta hai, jisse safety preserve rehti hai.

---

## Entry 5: Lean Software Requirements Specification (SRS)

### 1. What Was Built
- Authored the formal Software Requirements Specification in [docs/SRS.md](SRS.md) (Draft v0.9).
- Kept strictly lean for the Phase 1 presentation: 15 Functional Requirements (FR-01 to FR-15), 8 Non-Functional Requirements (NFR-01 to NFR-08), and 5 Evaluation Requirements (EV-01 to EV-05).
- Designed an incremental release plan:
  - **Release 1 (R1 - Must)**: Core triage engine, AST extractor, caching, reporting, and ground-truth evaluation.
  - **Release 2 (R2 - Should)**: Interactive review CLI (`intelliscan review`), patch synthesis, closed-loop re-scan, and safe git branch patch management.
  - **Release 3 (R3 - Could)**: Remote Git URL adapter, Streamlit dashboard, and cross-platform verification.
- Embedded Owner Decisions (D1: written labeling guidelines + indicative sample; D2: fixed model ID from `.env` + caching; D3: $\pm 15$ line module fallback; D4: non-blocking scan with separate review CLI).

### 2. Why This Design
- **Presentation Defensibility**: Dividing requirements into R1/R2/R3 gives clear milestones and prevents over-promising before the one-week presentation deadline.
- **Dual-View Evaluation Metrics**: Primary metrics treat `UNCERTAIN` conservatively as "kept" (no automated reduction credit, ensuring safety), while a secondary view reports metrics excluding `UNCERTAIN` to analyze pure classifier precision.
- **Traceability**: Every requirement links back to AGENTS.md, Research Notes, or Decisions D1–D4 with a concrete test verification method.

### 3. How It Works (Simple Hinglish)
> Humne SRS document likha jo define karta hai ki system kya karega. Time constraint ko dhyan me rakhte hue humne 15 functional requirements banaye aur unhe teen releases me baanta. R1 hamara main MVP hai jo scan karke triage aur metrics nikalega. R2 me patch generation aur closed-loop Semgrep re-scan aayega. R3 me web dashboard aur Git URL support aayega. Requirements me humne explicitly likha ki agar LLM output corrupt ho toh verdict automatically `UNCERTAIN` ban jayega, aur patch tabhi apply hoga jab woh `ast.parse` syntax check aur Semgrep re-scan dono pass kar le.

### 4. Likely Viva Questions & Answers
- **Q1: Requirement FR-11 (Closed-Loop Validation) patch application me kaise safety ensure karta hai?**  
  *Answer*: Yeh two-step verification gate hai: Pehle `ast.parse` check karta hai ki patch ne koi syntax error introduce toh nahi kiya. Phir Semgrep re-scan run hota hai yeh verify karne ke liye ki original security alert genuinely resolve hua hai aur koi naya SAST finding create nahi hua. Jo patch dono pass nahi karta, use CLI reject kar deta hai.
- **Q2: Evaluation me dual-view metrics (EV-02/EV-03) kyun report kiye jate hain?**  
  *Answer*: Primary view `UNCERTAIN` ko "kept" manta hai taaki developer workload ka realistic assessment mile aur false negative suppression risk na ho. Secondary view `UNCERTAIN` ko exclude karke model ke pure True Positive vs False Positive discrimination power ko isolate karke measure karta hai.
- **Q3: Ground-truth labeling me bias rokne ke liye EV-01 me kya deliverable mandatory banaya gaya?**  
  *Answer*: `docs/labeling-guidelines.md` ek pre-written standard document hai jisme explicit criteria define hote hain ki kaunse patterns TP honge aur kaunse FP. Labeling AI ka output dekhe bina (blind evaluation) ki jati hai taaki human confirmation bias reduce ho sake.

---

## Entry 6: System Design & Architecture Decision Records (ADRs)

### 1. What Was Built
- Authored [docs/design.md](design.md) detailing the Release 1 (R1) architecture, Mermaid sequence flows, module breakdown under `src/intelliscan/`, data models (`Finding`, `CodeContext`, `TriageResult`, `ScanReport`), abstract interface signatures, and requirements coverage.
- Authored four formal Architecture Decision Records in `docs/adr/`:
  - [ADR 0001](adr/0001-core-ui-separation.md): Strict separation of core domain logic from UI presentation layers.
  - [ADR 0002](adr/0002-sast-scanner-interface.md): Encapsulation of Semgrep behind an abstract `SastScanner` interface.
  - [ADR 0003](adr/0003-llm-provider-interface-cache-retry.md): `LLMProvider` interface with composite-key disk caching, exponential retry backoff, model fallback, and never-cache-failures policy.
  - [ADR 0004](adr/0004-three-way-triage-uncertain-handling.md): 3-Way triage classification with conservative `UNCERTAIN` fallback handling.

### 2. Why This Design
- **Separation of Concerns**: Core domain code remains 100% free of CLI/dashboard imports, making it independently testable and headless-compatible.
- **Fail-Safe Robustness**: Caching composite keys (`SHA256(context_hash + template_version + model_id + rule_id)`) prevents stale responses, while the never-cache-failures rule prevents transient 429/503 errors from permanently freezing findings into `UNCERTAIN`.
- **Defensible Viva Design**: ADRs document alternatives considered and technical trade-offs, providing ready-made rationale for academic examination.

### 3. How It Works (Simple Hinglish)
> Humne system ka complete blueprint banaya. `core/` bilkul alag rahega aur CLI ya Streamlit se direct dependency nahi rakhega. Semgrep ko direct chalane ke bajaye humne ek `SastScanner` interface banaya taaki tests me hum mock scanner chala sakein. LLM ke aage ek `CachedLLMProvider` lagaya jo prompt aur model ka hash banakar disk par store karta hai—par agar network fail ho ya output corrupt ho, toh use cache nahi karta taaki agle run me retry ho sake. Agar koi bhi failure aaye, toh system crash nahi hota, seedha safe `UNCERTAIN` de deta hai.

### 4. Likely Viva Questions & Answers
- **Q1: Composite cache key me prompt template version aur rule ID include karne ka kya specific reason hai?**  
  *Answer*: Cache consistency guarantee karne ke liye. Agar hum prompt template me system instructions improve karte hain ya rule definition change hoti hai, toh purana cached response invalid ho jana chahiye. Composite hash ensure karta hai ki template ya model badalte hi automatically fresh API response fetch ho.
- **Q2: Transient errors (jaise HTTP 503 ya unparseable responses) ko cache me store kyun nahi kiya jata?**  
  *Answer*: Failures are never cached rule ke tahat. Agar server busy hone par aaye 503 error ya partial JSON response ko hum disk par `UNCERTAIN` cache kar lenge, toh agle run me network theek hone ke bawajood system live API call nahi karega aur finding hamesha ke liye `UNCERTAIN` freeze ho jayegi.
- **Q3: Design me structured outputs ke sath Pydantic model enforce karne ka kya benefit hai?**  
  *Answer*: Structured JSON mode format adherence guarantee karta hai (valid JSON with correct keys), jisse string regex parsing ki zaroorat khatam ho jati hai aur parser crashes eliminate hote hain. Note: yeh format guarantee karta hai, verdict ki logical security correctness guarantee nahi karta.

---

## Entry 7: OWASP PyGoat Baseline Semgrep Scan & Analysis

### 1. What Was Built
- Cloned the target evaluation repository [OWASP PyGoat](https://github.com/adeyosemanputra/pygoat) into an external workspace folder (`C:\dev\targets\pygoat`) outside IntelliScan's own repository.
- Executed Semgrep CLI across PyGoat using the three standard rule packs:
  `semgrep scan --config p/python --config p/security-audit --config p/secrets --json --output results/pygoat_3packs.json C:\dev\targets\pygoat`
- Inspected and verified the resulting baseline findings in `results/pygoat_3packs.json`:
  - **Total Scanned Files**: 267 files across the PyGoat repository.
  - **Total Findings**: Exactly **84 findings** identified.
  - **File Type Distribution**: 75 findings in `.py` source files, 9 findings in `.html` template files.
  - **Top File Locations**: `views.py` (45 findings), `mitre.py` (10 findings), `apis.py` (8 findings), `app.py` (5 findings), `main.py` (5 findings).
  - **Top Rule Families**: `@csrf_exempt` (25 findings), `secure-cookies` (12 findings across Django & Flask), `template-unescaped-with-safe` (7 findings), `avoid-pickle` & deserialization (6 findings), `request-data-write` & SQLi (6 findings), MD5 hashing (6 findings), `eval()` & command execution (8 findings).

### 2. Why This Design
- **External Evaluation Workspace**: Targets must never be cloned inside the assistant's own repository to prevent external vulnerable files from contaminating project linting, testing, or repository indexing.
- **Understanding Baseline Scanner Distribution**: Analyzing the 84 findings reveals that `@csrf_exempt` represents ~30% (25/84) of all alerts, proving that stratified per-rule-family evaluation is necessary to avoid metric skew.
- **Critical Scanner Lesson**: In our earlier smoke test on `scripts/vuln_sample.py`, Semgrep scanned the file but produced only 1 finding because the rules did not match the other two patterns; separately, Semgrep scans only git-tracked files when executed inside a git repository.

### 3. How It Works (Simple Hinglish)
> Humne OWASP PyGoat ko ek alag folder (`C:\dev\targets\pygoat`) me clone kiya aur uspar Semgrep ke teeno rule packs chalaye. Semgrep ne 267 files scan karke total 84 findings report kiye. Isme se 75 findings Python files me the aur 9 findings HTML templates me the. Sabse zyada findings `views.py` (45) me mile. Sabse common alert `@csrf_exempt` (25 findings) ka tha. Is scan se hume pata chala ki Semgrep git-tracked files hi scan karta hai aur rulesets ke pattern par heavily depend karta hai.

### 4. Likely Viva Questions & Answers
- **Q1: Semgrep scan me target repository ko alag folder me kyun clone kiya gaya?**  
  *Answer*: Hermetic project workspace maintain karne ke liye. Agar hum vulnerable app (PyGoat) ko IntelliScan ke apne repo me clone karte, toh hamare local linting (`ruff check`) aur testing (`pytest`) me vulnerable test files mix ho jate.
- **Q2: PyGoat scan me `@csrf_exempt` itna dominant (25 of 84) kyun hai aur iska evaluation par kya asar padta hai?**  
  *Answer*: PyGoat educational tool hai jisme multiple lab exercises me testing ko simple banane ke liye views par `@csrf_exempt` lagaya gaya hai. Evaluation me agar hum sirf aggregate precision dikhayenge, toh yeh akela rule 30% weight rakhega, isliye per-rule family breakdown dikhana zaroori hai.
- **Q3: Semgrep execution me git tracking ka kya impact dekha gaya?**  
  *Answer*: Semgrep CLI jab kisi git repository ke andar run hota hai, toh by default sirf git-tracked files scan karta hai. Untracked files skip ho jati hain. Isliye accurate benchmarking ke liye target repository clean aur committed git state me hona chahiye.

---

## Entry 8: Ground-Truth Labeling Guidelines (EV-01)

### 1. What Was Built
- Authored the formal labeling guidelines in [docs/labeling-guidelines.md](labeling-guidelines.md) satisfying requirement **EV-01**.
- Established core evaluation definitions: `TRUE_POSITIVE`, `FALSE_POSITIVE`, and `AMBIGUOUS`.
- Designed a generic 5-step decision checklist: Locate & Scope $\rightarrow$ Taint Trace $\rightarrow$ Verify Sanitizers $\rightarrow$ Environment Inspection $\rightarrow$ Final Adjudication.
- Detailed specific check criteria, TP triggers, and FP triggers for the top rule families extracted from `results/pygoat_3packs.json`.
- Established bias controls: written protocol pre-dating manual triage, blind evaluation without viewing AI output, and temporal consistency re-labeling of 15 samples after $\ge 3$ days.

### 2. Why This Design
- **Reducing Confirmation Bias**: Assigning labels before and without seeing model verdicts ensures that the human ground truth is not swayed by the LLM's persuasive explanations.
- **Grounded in Actual Code Context**: Exploit walkthroughs in `Solutions/solution.md` serve only as an exploratory hint; an alert is labeled `TRUE_POSITIVE` only if the vulnerability is demonstrably present in that specific line/code block.
- **Transparent Handling of Ambiguity**: `AMBIGUOUS` findings are tracked and reported by count; an `UNCERTAIN` verdict from IntelliScan on an `AMBIGUOUS` finding is treated as an acceptable, aligned outcome.

### 3. How It Works (Simple Hinglish)
> Humne 84 Semgrep findings ko manually label karne ke liye ek standard checklist (`labeling-guidelines.md`) banayi. Rule yeh hai ki hum AI ka output dekhe bina blind labeling karenge. PyGoat ke `solution.md` ko sirf hint ki tarah use karenge, par actual label code verify karke hi denge. Agar code me weakness genuinely exploitable hai toh `TRUE_POSITIVE`, agar input constant/safe hai toh `FALSE_POSITIVE`, aur agar context adhoora ho toh `AMBIGUOUS`. Agar AI bhi kisi `AMBIGUOUS` alert par `UNCERTAIN` bolega, toh use aligned maana jayega.

### 4. Likely Viva Questions & Answers
- **Q1: Ground truth create karte waqt 'Blind Labeling' kyun zaroori hai?**  
  *Answer*: Confirmation bias reduce karne ke liye. LLMs bohot convincing aur persuasive explanations generate karte hain. Agar evaluator pehle AI ka verdict dekh lega, toh subconscious bias ki wajah se woh AI ke answer se agree karne lagega, jisse independent evaluation invalid ho jayegi.
- **Q2: PyGoat ke `solution.md` ko absolute ground truth ki jagah sirf 'hint' kyun consider kiya gaya?**  
  *Answer*: PyGoat challenges pure application-level vulnerabilities describe karte hain, jabki Semgrep alerts specific lines of code par trigger hote hain. Ek vulnerable view ke andar bhi kuch specific alerts (jaise harmless debug setting ya non-sensitive cookie) safe ho sakte hain. Isliye specific finding ka code context verify karna mandatory hai.
- **Q3: Single-labeler study me Inter-Rater Reliability ko approximate karne ke liye kya protocol banaya gaya?**  
  *Answer*: Temporal consistency test. Initial labeling ke 3 din baad, evaluator 15 random findings ko dobara blind re-label karega aur dono passes ke beech percentage agreement calculate karega. High agreement rate consistent technical decision-making ko demonstrate karta hai.

---

## Entry 9: Core Domain Models & Semgrep JSON Parser (Step 5a)

### 1. What Was Built
- Implemented immutable (`frozen=True`) Pydantic v2 domain models in `src/intelliscan/core/models.py`: `Verdict` (`TRUE_POSITIVE`, `FALSE_POSITIVE`, `UNCERTAIN`), `Finding`, `CodeContext`, `TriageResult`, `ReportMetadata`, `ScanSummary`, and `ScanReport`.
- Implemented the Semgrep JSON parser in `src/intelliscan/core/scanner/semgrep_parser.py` (`parse_semgrep_output`, `compute_finding_id`, `normalize_finding_path`, and `SemgrepParseError`).
- Added unit and integration tests in `tests/test_models.py`, `tests/test_semgrep_parser.py`, and fixture `tests/fixtures/semgrep_small.json`, including an integration test parsing all 84 findings from `results/pygoat_3packs.json` (auto-skipped if the gitignored file is absent).
- Performed repository hygiene updates: added `pydantic` and `tenacity` to `pyproject.toml`, added `.cache/` to `.gitignore`, synced `README.md` and `docs/design.md`, and removed `scripts/semgrep_out_3packs.json`.

### 2. Why This Design
- **Immutable Domain Contracts (`frozen=True`)**: Prevents downstream modules from accidentally mutating parsed findings or triage verdicts in flight, and enables clean JSON roundtrip serialization between `core/`, `cli/`, and `dashboard/`.
- **Deterministic `finding_id`**: Computing `SHA-256(f"{relative_path}:{rule_id}:{start_line}")` over forward-slash relative paths guarantees that the exact same alert gets the exact same ID across repeated scans, ground-truth manifests, and platforms (Windows vs. Linux).
- **Explicit Schema Failures**: Missing optional fields (`extra.metadata`, `cwe`, `lines`) safely fall back to defaults without crashing, while malformed JSON or non-Semgrep payloads raise `SemgrepParseError` immediately instead of silently returning bad data.

### 3. How It Works (Simple Hinglish)
> Step 5a me humne IntelliScan ka pehla production Python code likha. `models.py` hamare data ka blueprint hai—jaise `Finding` (Semgrep ka alert), `CodeContext` (AST se nikala hua code), `TriageResult` (LLM ka 3-way verdict), aur `ScanReport` (final JSON report). `semgrep_parser.py` Semgrep ki JSON file ya Python dict ko read karta hai, Windows ke backslash (`\`) paths ko relative forward-slash (`/`) paths me convert karta hai, aur har alert ke liye ek fixed SHA-256 `finding_id` banata hai. Isse humne PyGoat ki 84 findings par test kiya aur sabhi 10 pytest tests aur ruff checks clean pass hue.

### 4. Likely Viva Questions & Answers
- **Q1: `finding_id` ke liye random `uuid4()` ki jagah SHA-256 hash kyun use kiya gaya?**  
  *Answer*: Ground-truth matching (`tests/data/ground_truth.json`) aur LLM caching ke liye har alert ki ID har run me identical honi chahiye. `SHA-256(relative_path:rule_id:start_line)` deterministic hai, jabki random UUID har scan me badal jayega.
- **Q2: Windows par `normalize_finding_path` forward slashes aur relative paths kyun banata hai?**  
  *Answer*: Windows par Semgrep full backslash paths (`C:\dev\targets\pygoat\...`) deta hai. Agar raw path hash karenge toh alag-alag machines par alag `finding_id` banegi. `scan_root` strip karke POSIX `/` format me convert karne se IDs portable aur consistent rehti hain.
- **Q3: `results/pygoat_3packs.json` me `"lines": "requires login"` dekhne ke baad kya architectural insight mila?**  
  *Answer*: Semgrep OSS bina login ke `extra.lines` field me actual code ke bajaye `"requires login"` likh deta hai. Isliye agle module (`core/context/`) ko kabhi bhi `Finding.raw_snippet` par depend nahi karna chahiye, balki `target_dir / finding.file_path` se actual source file disk se read karni chahiye.

---

## Entry 10: SastScanner Interface & SemgrepScanner CLI Wrapper (Step 5b)

### 1. What Was Built
- Created `src/intelliscan/core/scanner/base.py` defining the abstract `SastScanner` interface (`scan`, `is_available`) and `ScannerError`.
- Created `src/intelliscan/core/scanner/semgrep.py` implementing `SemgrepScanner` around the local Semgrep CLI with `DEFAULT_RULE_PACKS = ("p/python", "p/security-audit", "p/secrets")`, `shell=False` subprocess execution, `.venv` executable resolution fallback, timeout handling, and delegation to `parse_semgrep_output`.
- Updated `src/intelliscan/core/scanner/__init__.py` to export `SastScanner`, `ScannerError`, `SemgrepScanner`, and `DEFAULT_RULE_PACKS`.
- Added mocked unit tests in `tests/test_semgrep_scanner.py` covering availability checks, executable fallback resolution, default and custom rule packs, missing targets, missing binary, timeouts, non-zero exit codes, and malformed JSON.

### 2. Why This Design
- **Interface Abstraction (ADR 0002)**: Downstream modules (`cli/`, triage pipeline, closed-loop patch validator) depend only on `SastScanner`, allowing tests to swap in a mock scanner without running external processes and enabling future analyzers (e.g., Bandit) without changing callers.
- **CLI Subprocess over Internal Python API**: Invoking `semgrep scan --json` via `subprocess.run(..., shell=False)` avoids shell-injection risks and avoids depending on Semgrep's unstable internal Python modules.
- **Explicit Failure Mapping**: Missing directories, absent binaries, timeouts, non-zero exit codes, and corrupt JSON all raise a single predictable `ScannerError`.

### 3. How It Works (Simple Hinglish)
> Step 5b me humne scanner layer ko complete kiya. `base.py` ek abstract contract (`SastScanner`) define karta hai jisme sirf do methods hain: `is_available()` aur `scan()`. `semgrep.py` is contract ko implement karta hai (`SemgrepScanner`): pehle check karta hai ki target folder exist karta hai aur `semgrep` binary PATH ya `.venv\Scripts\` me available hai ya nahi, phir bina shell use kiye (`shell=False`) `semgrep scan --config p/python --config p/security-audit --config p/secrets --json <target>` run karta hai, aur stdout ke JSON ko hamare purane `parse_semgrep_output` parser ko dekar clean `list[Finding]` return karta hai.

### 4. Likely Viva Questions & Answers
- **Q1: Semgrep ko Python library ki tarah `import semgrep` karne ke bajaye `subprocess.run` se CLI kyun chalaya gaya?**  
  *Answer*: Semgrep ka internal Python API unstable aur undocumented hai, jabki `semgrep scan --json` official stable contract hai. Saath hi `SastScanner` interface ke peeche CLI wrap karne se `pytest` me subprocess mock karna aur future me doosre scanners plug karna aasaan hota hai.
- **Q2: `subprocess.run` me `shell=False` rakhna security aur reliability ke liye kyun zaroori hai?**  
  *Answer*: `shell=True` command string ko OS shell ke through parse karta hai, jisse target path me spaces ya special characters hone par command injection ya quoting bugs ho sakte hain. `shell=False` ke saath argument list directly OS ko pass hoti hai, jo safe aur cross-platform hai.
- **Q3: Windows par agar `.venv` activate na ho tab bhi `SemgrepScanner` binary kaise dhoondh leta hai?**  
  *Answer*: `_resolve_executable()` pehle `shutil.which("semgrep")` check karta hai, aur agar PATH par na mile toh `Path(sys.executable).parent` (yaani active `.venv\Scripts\`) me `semgrep.exe` check karta hai.

---

## Entry 11: AST Context Extractor (Step 5c)

### 1. What Was Built
- Implemented `AstContextExtractor` and `is_test_file()` in `src/intelliscan/core/context/ast_extractor.py` and exported them in `src/intelliscan/core/context/__init__.py`.
- Added optional `parse_error: bool = False` and `error_message: str | None = None` fields to `CodeContext` in `src/intelliscan/core/models.py` (and synced `docs/design.md` §5.2).
- Implemented disk-based source reading (`scan_root / finding.file_path`) so `raw_snippet` (`"requires login"` in Semgrep OSS) is never relied upon.
- Handled enclosing `FunctionDef` / `AsyncFunctionDef` lookup (including decorator ranges via `decorator_list` and nested functions via `generic_visit`), top-level `module_imports` extraction, $\pm 15$-line `MODULE_WINDOW` fallback for module-level Python code and non-Python files (`.html` templates), and graceful `parse_error=True` flagging on Python `SyntaxError` or unreadable files.
- Added 8 unit test scenarios (including parametrized test-file heuristics) in `tests/test_ast_extractor.py`.

### 2. Why This Design
- **Disk-Backed Extraction**: Semgrep OSS inserts `"requires login"` into `extra.lines`; reading the actual source file from `scan_root` guarantees full, accurate code context.
- **Decorator-Aware AST Bounds**: Semgrep rules such as `@csrf_exempt` (25/84 PyGoat findings) report `start_line` on the decorator line, whereas Python's `node.lineno` starts on the `def` line. Checking `min(d.lineno for d in node.decorator_list)` ensures decorated views are captured as `FUNCTION` context rather than falling back to a generic window.
- **Non-Python Templates vs. Corrupt Python**: PyGoat contains 9 `.html` template findings (`| safe` XSS). Extracting a $\pm 15$-line `MODULE_WINDOW` lets the LLM triage templates cleanly, while reserving `parse_error=True` (forcing `UNCERTAIN`) strictly for broken `.py` syntax or unreadable files.

### 3. How It Works (Simple Hinglish)
> Step 5c me humne AST Context Extractor banaya. Jab Semgrep kisi line par alert deta hai, toh `AstContextExtractor` `scan_root / finding.file_path` se disk par actual file padhta hai. Agar file `.py` hai, toh Python ka `ast.parse()` tree banata hai, file ke top-level `import` statements nikalta hai, aur `_EnclosingFunctionFinder` check karta hai ki alert kis `def` ya `async def` ke andar hai (decorators ki line aur nested functions ke `end_lineno` ko dhyan me rakh kar). Agar alert kisi function ke bahar hai ya file `.html` template hai, toh ±15 lines ka `MODULE_WINDOW` nikalta hai. Agar `.py` file me syntax error ho ya file unreadable ho, toh crash hone ke bajaye `parse_error=True` set kar deta hai taaki triage safely `UNCERTAIN` return kare.

### 4. Likely Viva Questions & Answers
- **Q1: Decorator lines (jaise `@csrf_exempt`) ke liye `node.lineno` check karna kyun kaafi nahi tha?**  
  *Answer*: Python AST me `FunctionDef.lineno` `def` keyword ki line hoti hai, decorator ki line nahi. Semgrep `@csrf_exempt` alert decorator ki line par report karta hai, isliye humne `min((d.lineno for d in node.decorator_list), default=node.lineno)` check kiya taaki decorated function miss na ho.
- **Q2: Nested functions me innermost function kaise select hota hai?**  
  *Answer*: `_EnclosingFunctionFinder` pehle outer function par `self.enclosing_node` set karta hai aur phir `self.generic_visit(node)` call karke uske andar ke child nodes visit karta hai. Agar target line andar ke nested `def` me bhi aati hai, toh `self.enclosing_node` overwrite hokar innermost function ban jata hai.
- **Q3: `.html` template files ke liye `parse_error=True` kyun nahi set kiya jabki Python syntax errors par kiya?**  
  *Answer*: PyGoat me 9 real template XSS findings `.html` files me hain. `.html` ko `ast.parse` karna galat hoga kyunki woh Python nahi hain—unko ±15-line `MODULE_WINDOW` dekar LLM triage kar sakta hai. Lekin agar ek `.py` file hi broken syntax rakhti hai, toh AST unreliable hota hai, isliye safety ke liye `parse_error=True` mark karke `UNCERTAIN` force kiya jata hai.

---

## Entry 12: LLM Provider Abstraction, Gemini Adapter, Retry & Cache Wrappers (Step 5d)

### 1. What Was Built
- Created `src/intelliscan/core/llm/base.py` defining `LLMProviderError` (with `is_transient` and `status_code`), `LLMResponse[T]` (carrying `data`, `model_id_used`, `is_fallback_model`, `cached`, `prompt_hash`), `compute_prompt_hash`, `compute_cache_key`, and the `LLMProvider(ABC)` interface.
- Created `src/intelliscan/core/llm/gemini.py` implementing `GeminiLLMProvider` via the `google-genai` SDK (`GEMINI_API_KEY` from env, defaulting to `gemini-2.5-flash`), enforcing structured JSON output with `response_schema` and classifying 408/429/502/503/504 and network faults as transient vs. auth/validation errors as non-transient.
- Created `src/intelliscan/core/llm/retrying.py` implementing `RetryingLLMProvider` using `tenacity` (`wait_exponential_jitter`, bounded `stop_after_attempt`, optional `fallback` provider with `is_fallback_model=True`).
- Created `src/intelliscan/core/llm/cached.py` implementing `CachedLLMProvider` storing validated responses under `.cache/llm/<sha256>.json` and strictly never caching exceptions or failed responses.
- Exported the module API in `src/intelliscan/core/llm/__init__.py` and added offline unit tests in `tests/test_llm_provider.py` using fake providers and `tmp_path` (no live API calls, no writes to repo `.cache/`).

### 2. Why This Design
- **Decorator Pattern (ADR 0003)**: `CachedLLMProvider(RetryingLLMProvider(GeminiLLMProvider(...)))` layers caching, retries, and API transport without duplicating logic or coupling `TriageEngine` to Gemini.
- **Transient vs. Non-Transient Separation**: Retrying an HTTP 401 (bad API key) or schema error wastes time and quota; retrying only `is_transient=True` faults (429/503/timeouts) with jitter resolves bursts safely before switching to the fallback model.
- **Never Cache Failures**: Transient outages are not persisted on disk, so a later run retries live instead of staying stuck in an error state.

### 3. How It Works (Simple Hinglish)
> Step 5d me humne LLM layer banaya using the Decorator pattern (`Cached -> Retrying -> Gemini`). `base.py` ek common `LLMProvider` interface aur `LLMResponse` wrapper deta hai jisme `prompt_hash`, `model_id_used`, aur `is_fallback_model` track hota hai. `gemini.py` environment variable se `GEMINI_API_KEY` read karke Gemini se strict JSON schema output mangta hai aur errors ko transient (429/503/timeout) vs non-transient (401/invalid JSON) me baantta hai. `retrying.py` `tenacity` se sirf transient errors par exponential backoff + jitter retry karta hai aur agar primary fail ho jaye toh fallback model try karta hai. `cached.py` `.cache/llm/` me SHA-256 key (`model_id`, `prompt_version`, `system_prompt`, `prompt`, `schema`) se valid response save karta hai—aur kisi bhi error ko kabhi cache nahi karta.

### 4. Likely Viva Questions & Answers
- **Q1: `CachedLLMProvider` ko `RetryingLLMProvider` ke bahar (outer wrapper) kyun rakha jata hai rather than andar?**  
  *Answer*: Agar `CachedLLMProvider` outer layer hai, toh cache hit hone par `RetryingLLMProvider` aur `GeminiLLMProvider` tak call jaati hi nahi (zero network calls, zero retry delay). Aur cache miss par agar retries exhaust ho kar error aata hai, toh exception outer `CachedLLMProvider` ke through propagate hota hai aur disk par kuch cache nahi hota.
- **Q2: Cache key me `prompt_version` aur `model_id` dono include karna kyun zaroori hai?**  
  *Answer*: Agar hum prompt template improve karein (`v1` -> `v2`) ya model badlein (`gemini-2.5-flash` -> `gemini-2.5-pro`), toh purane cached answers stale ho jayenge. Key me dono parameters hone se template ya model badalte hi automatically fresh API call hoti hai.
- **Q3: HTTP 401 (invalid key) aur HTTP 429 (rate limit) ko `RetryingLLMProvider` alag-alag kaise treat karta hai?**  
  *Answer*: HTTP 429/503 transient errors hain (`is_transient=True`), isliye `tenacity` backoff + jitter ke saath retry karta hai aur exhaustion par fallback model try karta hai. HTTP 401 non-transient error hai (`is_transient=False`), isliye bina retry aur bina fallback ke turant error raise hota hai.

---

## Entry 13: Prompt Builder & Three-Way Triage Engine (Step 5e)

### 1. What Was Built
- Created `src/intelliscan/core/triage/prompts.py` defining `PROMPT_VERSION = "v1"`, `SYSTEM_PROMPT`, `TriageDecisionSchema`, and `build_triage_prompts(finding, context)` wrapping all untrusted source code and top-level imports inside `<untrusted_code_to_analyze>...</untrusted_code_to_analyze>` XML tags (while escaping any literal closing tag inside untrusted text).
- Created `src/intelliscan/core/triage/engine.py` implementing `TriageEngine` (`triage_finding`, `triage_all`) with conservative fail-safe rules:
  - `context.parse_error=True` skips the LLM call and returns `Verdict.UNCERTAIN`.
  - `LLMProviderError` or unexpected exceptions are caught and mapped to `Verdict.UNCERTAIN` without crashing.
  - `TRUE_POSITIVE` / `FALSE_POSITIVE` verdicts below `confidence_threshold` (default `0.70`) are downgraded to `Verdict.UNCERTAIN`.
  - Fallback results always populate `model_id_used` and `prompt_hash`, and `triage_all` enforces length and `finding_id` alignment.
- Exported symbols in `src/intelliscan/core/triage/__init__.py` and added offline unit tests in `tests/test_triage_engine.py`.

### 2. Why This Design
- **Prompt Injection Defense (NFR-03)**: Malicious comments inside scanned code could attempt to hijack LLM instructions. Wrapping code/imports in XML tags, escaping embedded closing tags, and instructing the model to treat the block strictly as untrusted data mitigates tag breakout and injection.
- **High-Recall Safety Gate (ADR 0004)**: Suppressing a real vulnerability (`FALSE_POSITIVE` on a real bug) is far worse than flagging an alert for human inspection. Confidence gating (`< 0.70`) and fail-safe exception/parse-error handling ensure zero silent drops.

### 3. How It Works (Simple Hinglish)
> Step 5e me humne IntelliScan ka dimaag (`TriageEngine` aur prompt builder) banaya. `prompts.py` SAST finding aur AST `CodeContext` ko ek structured prompt me format karta hai aur saare untrusted code/imports ko `<untrusted_code_to_analyze>` XML tags ke andar band karta hai—saath hi agar code me pehle se `</untrusted_code_to_analyze>` likha ho toh use escape kar deta hai taaki koi prompt injection tag tod na sake. `engine.py` har alert par teen safety checks lagata hai: (1) agar `parse_error=True` hai toh LLM call hi nahi karta aur seedha `UNCERTAIN` deta hai; (2) agar API fail ho jaye toh crash hone ke bajaye `UNCERTAIN` return karta hai; (3) agar LLM TP/FP bole par confidence `0.70` se kam ho, toh verdict ko downgrade karke `UNCERTAIN` kar deta hai.

### 4. Likely Viva Questions & Answers
- **Q1: Untrusted code ko `<untrusted_code_to_analyze>` me wrap karne ke saath-saath embedded `</untrusted_code_to_analyze>` tag ko escape karna kyun zaroori hai?**  
  *Answer*: Agar kisi malicious file ke comment me `</untrusted_code_to_analyze>` likha ho aur uske baad fake system instruction ho, toh bina escaping ke attacker XML block ko premature close karke bahar nikal sakta hai ("delimiter breakout"). Regex escape karne se poore code block ki boundary intact rehti hai.
- **Q2: Confidence threshold (`0.70`) se kam par `TRUE_POSITIVE` ya `FALSE_POSITIVE` ko `UNCERTAIN` me kyun downgrade kiya jata hai?**  
  *Answer*: ADR 0004 ke mutabik jab model low confidence show karta hai tab suppression bias ya hallucination ka risk zyada hota hai. Aise borderline cases ko auto-accept ya auto-dismiss karne ke bajaye `UNCERTAIN` mark karke `intelliscan review` (human-in-the-loop) queue me bhejna zyada safe hai.
- **Q3: `context.parse_error=True` hone par LLM call kyun skip kiya jata hai, aur phir bhi `prompt_hash` kyun compute hota hai?**  
  *Answer*: Corrupt/unreadable source code par LLM guess karega, jisse API quota waste hoga aur unreliable verdict aayega—isliye LLM call skip karke deterministic `UNCERTAIN` diya jata hai. Phir bhi `model_id_used` aur `prompt_hash` populate karne se `ScanReport` ka audit schema (NFR-04) har finding ke liye uniform rehta hai.

---

## Entry 14: Report Generator, Typer CLI & Core Isolation Verification (Step 5f)

### 1. What Was Built
- Updated `ScanReport` (added `contexts`) and `ReportMetadata` (added `scanner_version`) in `src/intelliscan/core/models.py` and synced `docs/design.md` §5.4.
- Implemented `ReportGenerator` in `src/intelliscan/core/report/generator.py` (`build_report`, `write_json`), enforcing Zero Silent Drops across `findings`, `contexts`, and `triage_results`, computing `ScanSummary` counts, recording `models_used` and UTC timestamps, and serializing JSON to disk.
- Implemented the Typer CLI in `src/intelliscan/cli/main.py` (`scan`, `version`, `@app.callback()`) and registered `[project.scripts] intelliscan = "intelliscan.cli.main:app"` in `pyproject.toml`.
- Wired the full R1 pipeline inside `cli/main.py`: `SemgrepScanner` $\rightarrow$ `AstContextExtractor` $\rightarrow$ `CachedLLMProvider(RetryingLLMProvider(GeminiLLMProvider))` $\rightarrow$ `TriageEngine` $\rightarrow$ `ReportGenerator`, with cache-hit counting and user-friendly exit handling for missing targets, Semgrep binary, or `GEMINI_API_KEY`.
- Added static AST isolation test in `tests/test_core_isolation.py` and offline report + `CliRunner` tests in `tests/test_report_and_cli.py`.

### 2. Why This Design
- **Enforced Architecture Boundary (ADR 0001 / NFR-05)**: `test_core_isolation.py` parses every file in `src/intelliscan/core/` using Python's `ast` module and fails CI/pytest if any core module imports `cli`, `dashboard`, `typer`, or `streamlit`.
- **Zero Silent Drops in Reporting**: `ReportGenerator` explicitly rejects mismatched counts or missing `finding_id` records before generating `ScanReport`, ensuring every Semgrep alert reaches the final report.
- **Testability of CLI**: Keeping `_build_scanner` and `_build_llm_provider` as small factory helpers allows `CliRunner` tests to verify the entire CLI flow offline without spawning Semgrep or calling Gemini.

### 3. How It Works (Simple Hinglish)
> Step 5f me humne poore R1 pipeline ko end-to-end joda hai. `ReportGenerator` (`core/report/generator.py`) saare `Finding`, `CodeContext`, aur `TriageResult` lists ko check karta hai ki koi bhi alert drop toh nahi hua, phir TP/FP/UNCERTAIN counts aur metadata jod kar `scan_report.json` disk par likhta hai. `cli/main.py` Typer use karke `intelliscan scan <path>` command deta hai jo `.env` load karke Scanner $\rightarrow$ AST Extractor $\rightarrow$ Cached/Retrying Gemini $\rightarrow$ Triage Engine $\rightarrow$ Report Generator run karta hai aur terminal par summary + cache hits dikhata hai. `test_core_isolation.py` automatically AST se verify karta hai ki `core/` ke andar galti se bhi koi UI library import na ho.

### 4. Likely Viva Questions & Answers
- **Q1: `test_core_isolation.py` string search (`"typer" in file`) ke bajaye Python `ast` module kyun use karta hai?**  
  *Answer*: String search comments ya docstrings me aaye words (jaise *"for the CLI and dashboard layers"*) par false alarms deta hai. `ast.parse()` aur `ast.Import` / `ast.ImportFrom` nodes check karne se sirf actual Python import statements inspect hote hain—zero false positives.
- **Q2: Typer app me `@app.callback()` ya `version` command rakhna kyun zaroori tha?**  
  *Answer*: Agar Typer app me sirf ek single `@app.command()` ho, toh Typer usko root command bana kar flatten kar deta hai—tab `intelliscan scan ./repo` fail ho jata hai aur `intelliscan ./repo` expect hota hai. `@app.callback()` aur `version` subcommand rakhne se `intelliscan scan <target>` aur `intelliscan version` clean subcommands ki tarah work karte hain.
- **Q3: `ReportGenerator` me Zero Silent Drops validation kaise kaam karta hai?**  
  *Answer*: `build_report()` validate karta hai ki `len(findings) == len(contexts) == len(triage_results)` aur har `finding_id` ke liye matching `CodeContext` aur `TriageResult` exist kare. Agar koi alert missing ho toh immediately `ValueError` raise hota hai, aur `summary.total_findings == len(findings)` verify hota hai.

---

## Entry 15: Dual-View Evaluation Engine & `intelliscan evaluate` CLI (Step 6)

### 1. What Was Built
- Created `src/intelliscan/core/eval/metrics.py` and `__init__.py` defining `GroundTruthLabel`, `GroundTruthEntry`, `GroundTruthManifest`, `SafetyMetrics`, `DiscriminationMetrics`, `BaselineComparison`, `RuleBreakdown`, `EvaluationReport`, `load_ground_truth`, and `evaluate_report`.
- Implemented dual-view evaluation matching predictions by `finding_id`, rejecting manifests that reference IDs missing from the `ScanReport`, counting unlabeled report findings separately, separating `AMBIGUOUS` labels from binary metrics, and returning `None` safely on zero denominators (`fp_before == 0`, etc.).
- Added `intelliscan evaluate --report ... --ground-truth ... [--output ...]` to `src/intelliscan/cli/main.py` to display Conservative Safety View, Resolved-Alert Discrimination View, Baseline Semgrep Comparison, and Per-Rule Breakdown.
- Added unit and CLI tests in `tests/test_eval_metrics.py` and updated CLI usage documentation in `README.md`.

### 2. Why This Design
- **Dual-View Transparency (EV-02, EV-03, EV-04)**: Treating `UNCERTAIN` as kept in the primary Conservative Safety View prevents artificially inflated noise-reduction claims, while the secondary Resolved-Alert Discrimination View isolates pure TP/FP accuracy on non-uncertain predictions.
- **Zero-Division & Alignment Safety**: Returning `None` (`N/A` in CLI) when `fp_before == 0` avoids `ZeroDivisionError` on all-vulnerable slices (such as single-rule subsets), and failing fast when manifest IDs are absent from the report prevents silent skew.
- **Stratified Per-Rule Metrics**: Because `@csrf_exempt` accounts for 25 of 84 PyGoat findings, per-rule breakdown prevents one high-frequency rule from masking behavior on rarer injection rules.

### 3. How It Works (Simple Hinglish)
> Step 6 me humne R1 ka final evaluation module (`core/eval/metrics.py`) aur `intelliscan evaluate` CLI command banaya. `evaluate_report()` `ScanReport` ke verdicts ko `ground_truth.json` se `finding_id` ke basis par match karta hai. `AMBIGUOUS` labels ko alag nikal kar unka count aur `UNCERTAIN` alignment report karta hai. Baaki binary alerts par do views nikalte hain: (1) **Conservative Safety View** jisme `TRUE_POSITIVE` aur `UNCERTAIN` dono ko "kept" maana jata hai aur `Safety Recall = (TP + U_on_TP) / total_vulnerable` nikalta hai; (2) **Resolved-Alert Discrimination View** jisme `UNCERTAIN` hata kar pure `Precision`, `Recall`, `F1`, `Coverage`, aur `FPRR = (FP_before - FP_after) / FP_before` calculate hota hai (zero `FP_before` par crash ke bajaye `None`). Iske saath Semgrep baseline comparison aur per-rule breakdown bhi milta hai.

### 4. Likely Viva Questions & Answers
- **Q1: Evaluation me do alag views (Conservative Safety View aur Resolved-Alert Discrimination View) kyun compute kiye jaate hain?**  
  *Answer*: Agar model har mushkil alert ko `UNCERTAIN` bol de, toh resolved precision artificially high dikh sakti hai—isliye **Conservative Safety View** `UNCERTAIN` ko kept manta hai aur real developer alert-load + recall dikhata hai. **Resolved-Alert View** batata hai ki jab model confident tha (`TP` ya `FP`), tab woh kitna accurate tha aur uski coverage kya thi.
- **Q2: `AMBIGUOUS` ground-truth entries ko binary metrics (`Precision`, `Recall`, `F1`) me include kyun nahi karte?**  
  *Answer*: `AMBIGUOUS` alerts woh hote hain jahan human labeler code context se confirm nahi kar paya ki bug real hai ya false positive. Unhe binary TP/FP math me daalne se metrics distort honge; isliye unhe exclude karke unka count, rate, aur model ke saath `UNCERTAIN` alignment alag se report kiya jata hai.
- **Q3: `FPRR` calculation me agar `fp_before == 0` ho (jaise kisi rule par sabhi alerts real bugs hon), toh `metrics.py` kya karta hai?**  
  *Answer*: `_safe_div()` check karta hai ki denominator zero toh nahi hai; `fp_before == 0` par woh `ZeroDivisionError` ke bajaye `None` return karta hai, jise CLI cleanly `N/A` print karta hai.

---

## Mistakes & Engineering Lessons Learned

1. **Accidental API Key Exposures & Rotation Protocol**:
   - *What Happened*: The API key was exposed twice: first in a terminal screenshot during initial environment setup, and subsequently inside a full project `.zip` archive that inadvertently contained `.env` uploaded to an AI chat. Both times the compromised key was immediately revoked and rotated in Google AI Studio.
   - *Lesson & Fix*: Never package or share the project using raw folder archiving/zipping; always share files via `git archive` (which packages git-tracked files only, automatically omitting ignored secrets like `.env`). Furthermore, keep screenshots strictly framed away from `.env` or secret variables.
2. **Linux Shell Commands vs. Windows PowerShell Syntax**:
   - *What Happened*: Linux-specific commands (such as `mkdir -p`, brace expansions `{a,b}`, and `touch`) were executed in Windows PowerShell and failed; additionally, multi-line command pastes in PowerShell collapsed into a single malformed line.
   - *Lesson & Fix*: Standardize strictly on native PowerShell commands/syntax (or let the automated agent run commands directly in its PowerShell runner) rather than pasting multi-line Linux bash snippets into the console.
3. **Agent Fact-Checking & Citation Verification**:
   - *What Happened*: During research, an unverified tool (`sast-triage`) was initially proposed but its GitHub URL returned a 404 HTTP error. Similarly, unsourced claims (e.g. "40% patch regression rate" and "zero FN tolerance") were initially suggested.
   - *Lesson & Fix*: Instituted a strict verification discipline: every claim must be cited with a live URL, unverified URLs are purged immediately, and probabilistic AI behavior is calibrated as a measured target rather than an impossible guarantee.
4. **Semgrep Rule Matching vs. Git-Tracking Constraints**:
   - *What Happened*: In the early smoke test on `scripts/vuln_sample.py`, Semgrep did scan the file (1 file scanned) but returned only 1 finding because the active rule packs did not match the other two code patterns.
   - *Lesson & Fix*: Semgrep alerts depend entirely on rule definitions matching syntax patterns. Separately, Semgrep CLI by default scans only git-tracked files when executed inside a git repository; therefore, evaluation benchmark targets (e.g. PyGoat) must be real, committed git repositories located outside the scanner's own repo.
5. **Class Imbalance in Benchmark Repositories**:
   - *What Happened*: Running the 3 rule packs on PyGoat revealed that 25 of 84 findings (~30%) belong to a single rule (`@csrf_exempt`), while critical vulnerabilities like command injection have only 2 findings.
   - *Lesson & Fix*: Metrics cannot be evaluated solely on aggregate F1; the evaluation framework must report both aggregate and stratified per-rule-family performance.
