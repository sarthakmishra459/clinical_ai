from __future__ import annotations

from app.models.state import AgentDecision, PatientState


MAX_STEPS = 20


def plan_next_action(state: PatientState) -> AgentDecision:
    if state.steps >= MAX_STEPS:
        return AgentDecision(action="finish", goal="Terminate safely", reasoning="Maximum agent steps exceeded.")
    if not state.pages and state.input_pdf:
        return AgentDecision(action="extract_pdf", goal="Ingest and classify PDF pages", reasoning="No page evidence has been extracted yet.")
    if state.pages and not state.evidence_store and "extract_facts" not in state.completed_actions:
        return AgentDecision(action="extract_facts", goal="Extract evidence-backed clinical facts", reasoning="Pages exist but patient facts are missing.")
    if state.principal_diagnosis is None and "search" not in state.completed_actions:
        return AgentDecision(action="search", goal="Search for principal diagnosis", reasoning="Principal diagnosis is required and missing.", query="principal diagnosis discharge diagnosis")
    if not state.discharge_medications and not state.admission_medications and "search" not in state.completed_actions:
        return AgentDecision(action="search", goal="Search medication records", reasoning="Medication lists are needed for reconciliation.", query="home medications discharge medications medication record")
    if not (state.medication_reconciliation.added or state.medication_reconciliation.removed or state.medication_reconciliation.modified) and (
        state.admission_medications or state.discharge_medications
    ):
        return AgentDecision(action="med_reconcile", goal="Reconcile admission and discharge medications", reasoning="Medication evidence is available but changes are not classified.")
    if "detect_conflicts" not in state.completed_actions:
        return AgentDecision(action="detect_conflicts", goal="Detect contradictions", reasoning="Clinical evidence must be checked for contradictory values.")
    if state.discharge_medications:
        if "drug_interactions" not in state.completed_actions:
            return AgentDecision(action="drug_interactions", goal="Check discharge medication interactions", reasoning="Medication safety review is required.")
    if not state.summary_json:
        return AgentDecision(action="safety_review", goal="Validate support and escalate unsafe fields", reasoning="Summary cannot be generated until unsupported fields are guarded.")
    return AgentDecision(action="finish", goal="Stop", reasoning="Summary draft exists and current required checks are complete.")
