from __future__ import annotations

from pathlib import Path

from app.workflow import run_agent
from sample_data.create_sample_pdf import create_sample_pdf


def test_langgraph_workflow_runs_to_draft() -> None:
    pdf = create_sample_pdf()
    state = run_agent(str(pdf), patient_id="pytest_patient")
    assert state.summary_json is not None
    assert state.trace
    assert Path("outputs/traces/pytest_patient_trace.json").exists()
    assert state.summary_json.label == "DRAFT FOR CLINICIAN REVIEW ONLY"
