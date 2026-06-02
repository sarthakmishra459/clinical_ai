# Agentic Clinical Discharge Summary Generator

Production-oriented take-home project for evidence-grounded clinical discharge summary drafting.

Every generated artifact is labeled:

**DRAFT FOR CLINICIAN REVIEW ONLY**

This system is a clinician-review draft generator, not an autonomous clinical documentation system.

## Architecture

The project implements a LangGraph agent loop with typed state, tool use, validation, conflict detection, medication reconciliation, escalation, observability, and a simulated learning loop.

```mermaid
flowchart TD
  A[Planner inspects PatientState] --> B{Next action?}
  B -->|No pages| C[PDF extraction + OCR]
  B -->|Facts missing| D[Evidence extraction/search]
  B -->|Meds available| E[Medication reconciliation]
  B -->|Evidence ready| F[Conflict detection]
  B -->|Discharge meds| G[Drug interaction tool]
  B -->|Pre-generation| H[Safety reviewer]
  H --> I[Summary generator]
  C --> A
  D --> A
  E --> A
  F --> A
  G --> A
  I --> A
  B -->|Complete or max steps| J[Partial/complete draft]
```

## Key Capabilities

- PDF ingestion with native PyMuPDF extraction and OCR fallback through Tesseract.
- Configurable OCR controls for large scanned PDFs: `OCR_MAX_PAGES`, `OCR_TIMEOUT_SECONDS`, `OCR_RENDER_SCALE`, and `OCR_PAGE_STRATEGY`.
- Page-level document classification for admission notes, progress notes, labs, medication records, nursing notes, discharge notes, handwritten forms, and unknown pages.
- Evidence-first state model. Clinical values use `EvidenceRecord` with source document, page, evidence text, and confidence.
- Dynamic planner loop. The planner inspects `PatientState`, chooses the next action, executes a tool, updates state, then replans.
- FAISS-backed document search using deterministic local embeddings, with fallback search if FAISS is unavailable.
- Medication reconciliation comparing admission and discharge medications for added, removed, and modified drugs.
- Mock drug interaction tool with escalation for high-risk pairs.
- Conflict detection for diagnoses, allergies, dates, medication plans, and discharge condition signals.
- Safety reviewer that replaces unsupported values with `MISSING - CLINICIAN REVIEW REQUIRED`, pending data with `PENDING RESULT`, and conflicts with explicit escalation.
- Failure handling with three retries, logged failures, safe continuation, and partial draft generation.
- Iteration control with `MAX_STEPS = 20`.
- JSON and human-readable trace files under `outputs/traces`.
- Simulated doctor review, reward metrics, correction memory, and improvement charts.
- Streamlit UI with summary, evidence, medication reconciliation, conflicts, escalations, trace, and learning metrics tabs.

## Folder Structure

```text
app/
  agents/
  tools/
  services/
  models/
  memory/
  evaluation/
  ui/
outputs/
  summaries/
  traces/
tests/
sample_data/
```

## Run Locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python sample_data/create_sample_pdf.py
streamlit run app/ui/streamlit_app.py
```

Set `GEMINI_API_KEY` in `.env` to use Gemini 2.5 Pro. Without a key, the system runs in deterministic local fallback mode.

For a large scanned PDF such as the 71-page assignment dataset, start with a bounded triage run:

```powershell
$env:OCR_MAX_PAGES='12'
$env:OCR_TIMEOUT_SECONDS='6'
$env:OCR_RENDER_SCALE='1.0'
$env:OCR_PAGE_STRATEGY='sample'
python -c "from app.workflow import run_agent; run_agent('patient.pdf', patient_id='patient')"
```

Increase `OCR_MAX_PAGES` for deeper extraction. Pages not OCR-processed are explicitly escalated and are never used as unsupported evidence.

## Docker

```bash
copy .env.example .env
docker compose up --build
```

Open `http://localhost:8501`.

## Run Tests

```bash
pytest --cov=app --cov-report=term-missing
```

## Run Evaluation

```bash
python sample_data/create_sample_pdf.py
python -c "from app.evaluation.run_evaluation import run_evaluation; run_evaluation(['sample_data/sample_patient.pdf'], iterations=3)"
```

Outputs:

- `outputs/evaluation.csv`
- `app/evaluation/improvement_curve.png`
- updated `app/memory/correction_memory.json`

## Safety Guardrails

The summary generator never populates unsupported clinical facts. Missing evidence produces:

```text
MISSING - CLINICIAN REVIEW REQUIRED
```

Pending data produces:

```text
PENDING RESULT
```

Detected contradictions are not resolved automatically. They are added to `ConflictRecord` and escalated for clinician review.

## Evidence Store

All extracted facts are represented as:

```json
{
  "value": "Urinary Tract Infection",
  "source_document": "sample_patient.pdf",
  "page": 5,
  "evidence_text": "Principal Diagnosis: Urinary Tract Infection",
  "confidence": "high"
}
```

No evidence means no clinical value is generated.

## Observability

Each agent step records:

- step number
- goal
- reasoning
- selected tool
- input
- output
- decision
- duration
- success

Trace files are written to `outputs/traces/{patient_id}_trace.json`.

LangSmith-compatible tracing can be enabled through environment variables used by LangChain/LangGraph:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=...
LANGSMITH_PROJECT=clinical-discharge-agent
```

## Limitations

This is a production-quality local implementation for a take-home assignment, but not a certified medical device. Rule-based extraction is included as a deterministic safety net. In production, extraction prompts, OCR confidence calibration, PHI handling, clinical terminology normalization, medication ontology linking, interaction databases, audit logging, and human-in-the-loop review workflows would require validation and governance.

## Future Improvements

- Add structured Gemini extraction prompts with JSON schema validation per document type.
- Use clinical embeddings and terminology normalization.
- Integrate RxNorm and a real drug interaction database.
- Add PHI redaction controls and role-based access.
- Add clinician approval workflow and signed finalization outside the AI system.
