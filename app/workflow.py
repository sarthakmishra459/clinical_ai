from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable

from app.agents.conflict_detector import detect_conflicts
from app.agents.extractor import extract_clinical_facts
from app.agents.med_reconciliation import reconcile_medications
from app.agents.planner import MAX_STEPS, plan_next_action
from app.agents.safety_reviewer import safety_review
from app.agents.summary_generator import generate_summary
from app.models.schemas import TraceStep
from app.models.state import PatientState
from app.tools.drug_interaction_tool import check_drug_interactions
from app.tools.escalation_tool import flag_for_clinician
from app.tools.pdf_tool import extract_pdf
from app.tools.search_tool import DocumentSearchTool


search_tool = DocumentSearchTool()


def _trace(state: PatientState, goal: str, reasoning: str, tool: str, tool_input: object, output: object, decision: str, duration: float, success: bool) -> None:
    state.trace.append(
        TraceStep(
            step=state.steps,
            goal=goal,
            reasoning=reasoning,
            selected_tool=tool,
            input=tool_input,
            output=output,
            decision=decision,
            duration=duration,
            success=success,
        )
    )


def _run_with_retries(state: PatientState, tool_name: str, fn: Callable[[], object], retries: int = 3) -> tuple[object | None, bool]:
    last_error: str | None = None
    for attempt in range(1, retries + 1):
        try:
            return fn(), True
        except Exception as exc:  # pragma: no cover - depends on external tool failures
            last_error = str(exc)
            state.tool_failures.append({"tool": tool_name, "attempt": attempt, "error": last_error})
    state.warnings.append(f"{tool_name} failed after {retries} attempts: {last_error}")
    return None, False


def planner_node(state: PatientState) -> PatientState:
    state.next_decision = plan_next_action(state)
    if state.next_decision.action != "finish":
        state.status = "running"
    return state


def tool_node(state: PatientState) -> PatientState:
    decision = state.next_decision
    if decision is None:
        decision = plan_next_action(state)
    state.steps += 1
    start = time.perf_counter()
    output: object | None = None
    success = True
    action = decision.action
    try:
        if action == "extract_pdf":
            output, success = _run_with_retries(state, "pdf_tool", lambda: extract_pdf(state.input_pdf or "", int(os.getenv("OCR_TEXT_THRESHOLD", "80"))))
            if success and output is not None:
                state.pages = output  # type: ignore[assignment]
                if state.pages and all(page.extraction_method == "ocr_skipped" for page in state.pages):
                    state.warnings.append("All pages require OCR, but Tesseract is unavailable or OCR budget is zero. Draft will contain only review-required placeholders.")
                search_tool.index(state.pages)
        elif action == "extract_facts":
            output, success = _run_with_retries(state, "extractor", lambda: extract_clinical_facts(state))
        elif action == "search":
            query = decision.query or decision.goal
            output, success = _run_with_retries(state, "search_tool", lambda: search_tool.search_documents(query))
            if success and output:
                state.evidence_store.extend(output)  # type: ignore[arg-type]
                extract_clinical_facts(state)
        elif action == "med_reconcile":
            output, success = _run_with_retries(state, "med_reconciliation_agent", lambda: reconcile_medications(state))
        elif action == "detect_conflicts":
            output, success = _run_with_retries(state, "conflict_detector", lambda: detect_conflicts(state))
        elif action == "drug_interactions":
            output, success = _run_with_retries(state, "drug_interaction_tool", lambda: check_drug_interactions(state.discharge_medications))
            for interaction in output or []:  # type: ignore[union-attr]
                if interaction.severity in {"high", "critical"}:
                    state.escalations.append(flag_for_clinician("urgent", f"Severe drug interaction: {interaction.interaction}", []))
        elif action == "safety_review":
            output, success = _run_with_retries(state, "safety_reviewer", lambda: safety_review(state))
            generate_summary(state)
        elif action == "finish":
            if state.steps >= MAX_STEPS and not state.summary_json:
                state.status = "partial"
                state.warnings.append("MAX_STEPS exceeded. Partial draft generated.")
                safety_review(state)
                generate_summary(state)
            output = {"status": state.status}
        else:
            state.warnings.append(f"Unknown planner action: {action}")
            success = False
    finally:
        if success and action not in state.completed_actions:
            state.completed_actions.append(action)
        duration = time.perf_counter() - start
        _trace(state, decision.goal, decision.reasoning, action, decision.model_dump(), _safe_output(output), "replan" if action != "finish" else "stop", duration, success)
    return state


def _safe_output(output: object | None) -> object:
    if hasattr(output, "model_dump"):
        return output.model_dump()  # type: ignore[no-any-return]
    if isinstance(output, list):
        return [item.model_dump() if hasattr(item, "model_dump") else item for item in output[:10]]
    return output


def should_continue(state: PatientState) -> str:
    if state.next_decision and state.next_decision.action == "finish":
        if state.summary_json is None:
            return "tool"
        return "end"
    if state.steps >= MAX_STEPS:
        state.next_decision = plan_next_action(state)
        return "tool"
    return "tool"


def build_graph():
    from langgraph.graph import END, StateGraph

    graph = StateGraph(PatientState)
    graph.add_node("planner", planner_node)
    graph.add_node("tool", tool_node)
    graph.set_entry_point("planner")
    graph.add_conditional_edges("planner", should_continue, {"tool": "tool", "end": END})
    graph.add_edge("tool", "planner")
    return graph.compile()


def run_agent(input_pdf: str, patient_id: str | None = None) -> PatientState:
    patient_id = patient_id or Path(input_pdf).stem
    initial = PatientState(patient_id=patient_id, input_pdf=input_pdf, document_name=Path(input_pdf).name)
    try:
        app = build_graph()
        final = app.invoke(initial)
        state = final if isinstance(final, PatientState) else PatientState.model_validate(final)
    except Exception:
        state = _manual_loop(initial)
    save_trace(state)
    save_summary(state)
    return state


def _manual_loop(state: PatientState) -> PatientState:
    while state.steps <= MAX_STEPS:
        planner_node(state)
        tool_node(state)
        if state.next_decision and state.next_decision.action == "finish":
            break
    return state


def save_trace(state: PatientState) -> Path:
    path = Path("outputs/traces") / f"{state.patient_id}_trace.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([step.model_dump() for step in state.trace], indent=2, default=str), encoding="utf-8")
    return path


def save_summary(state: PatientState) -> Path | None:
    if state.summary_json is None:
        return None
    path = Path("outputs/summaries") / f"{state.patient_id}_summary.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(state.summary_json.model_dump_json(indent=2), encoding="utf-8")
    report_path = path.with_suffix(".md")
    report_path.write_text(state.summary_report or "", encoding="utf-8")
    return path


MERMAID_WORKFLOW = """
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
"""
