from __future__ import annotations

import json
import os
import sys
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.evaluation.run_evaluation import run_evaluation
from app.evaluation.reviewer import simulate_doctor_review
from app.memory.correction_memory import CorrectionMemory
from app.workflow import MERMAID_WORKFLOW, run_agent
from app.models.schemas import EvidenceRecord
from app.models.state import PatientState


st.set_page_config(page_title="Agentic Clinical Discharge Summary Generator", layout="wide")
st.title("Agentic Clinical Discharge Summary Generator")


def _pdf_bytes(report: str) -> bytes:
    buffer = BytesIO()
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas

        c = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        y = height - 72
        for line in report.splitlines():
            if y < 72:
                c.showPage()
                y = height - 72
            c.drawString(72, y, line[:110])
            y -= 14
        c.save()
        return buffer.getvalue()
    except Exception:
        return report.encode("utf-8")


def _state_to_evidence_df(state) -> pd.DataFrame:
    return pd.DataFrame([item.model_dump() for item in state.evidence_store])


with st.sidebar:
    uploaded = st.file_uploader("Upload Patient PDFs", type=["pdf"], accept_multiple_files=False)
    
    num_pages = 71
    if uploaded:
        try:
            import fitz
            with fitz.open(stream=uploaded.getvalue(), filetype="pdf") as doc:
                num_pages = len(doc)
        except Exception:
            pass

    ocr_max_pages = st.slider("OCR page budget", min_value=0, max_value=max(71, num_pages), value=num_pages, step=1)
    ocr_timeout = st.slider("OCR timeout per page", min_value=1, max_value=15, value=10, step=1)
    ocr_scale = st.select_slider("OCR render scale", options=[0.5, 0.75, 1.0, 1.5, 2.0], value=1.0)
    ocr_strategy = st.selectbox("OCR page strategy", options=["sample", "first"], index=0)
    sample_pdf = Path("sample_data/sample_patient.pdf")
    if st.button("Create Sample PDF"):
        from sample_data.create_sample_pdf import create_sample_pdf

        sample_pdf = create_sample_pdf()
        st.success(f"Created {sample_pdf}")
    patient_id = st.text_input("Select Patient", value="patient_demo")
    run_clicked = st.button("Run Agent", type="primary")
    eval_clicked = st.button("Run Evaluation")
    review_clicked = st.button("Simulate Doctor Review")

if "agent_state" not in st.session_state:
    st.session_state.agent_state = None
if "review" not in st.session_state:
    st.session_state.review = None

if run_clicked:
    input_path = None
    if uploaded:
        upload_dir = Path("outputs/uploads")
        upload_dir.mkdir(parents=True, exist_ok=True)
        input_path = upload_dir / uploaded.name
        input_path.write_bytes(uploaded.getbuffer())
    elif sample_pdf.exists():
        input_path = sample_pdf
    else:
        from sample_data.create_sample_pdf import create_sample_pdf

        input_path = create_sample_pdf()
    with st.spinner("Running agent loop"):
        os.environ["OCR_MAX_PAGES"] = str(ocr_max_pages)
        os.environ["OCR_TIMEOUT_SECONDS"] = str(ocr_timeout)
        os.environ["OCR_RENDER_SCALE"] = str(ocr_scale)
        os.environ["OCR_PAGE_STRATEGY"] = ocr_strategy
        st.session_state.agent_state = run_agent(str(input_path), patient_id=patient_id)
        st.session_state.review = None

if eval_clicked:
    if not sample_pdf.exists():
        from sample_data.create_sample_pdf import create_sample_pdf

        sample_pdf = create_sample_pdf()
    with st.spinner("Running evaluation"):
        df = run_evaluation([str(sample_pdf)], iterations=3)
    st.success("Evaluation complete")
    st.dataframe(df, width="stretch")

state = st.session_state.agent_state
if review_clicked and state and state.summary_json:
    st.session_state.review = simulate_doctor_review(state.summary_json.model_dump())

# ----------------- Clinician Dashboard Redesign Components -----------------

def get_card_html(title: str, status: str, description: str):
    if status == "green":
        bg = "rgba(19, 115, 51, 0.15)"
        border = "#137333"
        text = "#81c784"
        icon = "✔"
    elif status == "yellow":
        bg = "rgba(176, 96, 0, 0.15)"
        border = "#b06000"
        text = "#ffb74d"
        icon = "⚠"
    else:  # red
        bg = "rgba(197, 34, 31, 0.15)"
        border = "#c5221f"
        text = "#e57373"
        icon = "⚠"
        
    return f"""
    <div style="
        background-color: {bg};
        border: 2px solid {border};
        border-radius: 8px;
        padding: 14px;
        height: 100px;
        margin-bottom: 12px;
        color: {text};
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    ">
        <div style="font-weight: 700; font-size: 1.05rem; margin-bottom: 4px;">{icon} {title}</div>
        <div style="font-size: 0.85rem; line-height: 1.3; color: #f8fafc;">{description}</div>
    </div>
    """

def draw_kpi_cards(state: PatientState, warning_statuses: dict):
    if "red" in warning_statuses.values():
        status_label = "HIGH RISK"
        status_color = "#e57373"
    elif "yellow" in warning_statuses.values():
        status_label = "REVIEW REQUIRED"
        status_color = "#ffb74d"
    else:
        status_label = "COMPLETE"
        status_color = "#81c784"
        
    score = 0
    if state.demographics.get("patient_id") and not any(ev.get("confidence") == "low" for ev in state.demographics.get("patient_id", {}).get("evidence", [])):
        score += 20
    if state.demographics.get("age"):
        score += 10
    if state.demographics.get("gender"):
        score += 10
    if state.admission_date and state.admission_date.confidence != "low":
        score += 10
    if state.discharge_date and state.discharge_date.confidence != "low":
        score += 10
    if state.principal_diagnosis and state.principal_diagnosis.confidence != "low":
        score += 10
    if state.hospital_course and state.hospital_course.confidence != "low":
        score += 10
    if state.discharge_condition and state.discharge_condition.confidence != "low":
        score += 10
    if state.discharge_medications or state.medication_reconciliation.added or state.medication_reconciliation.removed:
        score += 10
        
    c1, c2, c3, c4, c5 = st.columns(5)
    
    def kpi_card_html(title: str, val: str, val_color: str):
        return f"""
        <div style="
            background: linear-gradient(135deg, #1e293b, #0f172a);
            padding: 16px;
            border-radius: 12px;
            box-shadow: 0 4px 6px -1px rgba(0,0,0,0.3);
            border: 1px solid rgba(255,255,255,0.1);
            text-align: center;
            color: #f8fafc;
            min-height: 110px;
        ">
            <div style="font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; color: #94a3b8; margin-bottom: 6px;">{title}</div>
            <div style="font-size: 1.6rem; font-weight: 700; color: {val_color};">{val}</div>
        </div>
        """
        
    c1.markdown(kpi_card_html("Status", status_label, status_color), unsafe_allow_html=True)
    c2.markdown(kpi_card_html("Completion Score", f"{score}%", "#38bdf8"), unsafe_allow_html=True)
    c3.markdown(kpi_card_html("Evidence Count", str(len(state.evidence_store)), "#a78bfa"), unsafe_allow_html=True)
    c4.markdown(kpi_card_html("Conflict Count", str(len(state.conflicts)), "#f43f5e" if len(state.conflicts) > 0 else "#10b981"), unsafe_allow_html=True)
    c5.markdown(kpi_card_html("Escalation Count", str(len(state.escalations)), "#fbbf24" if len(state.escalations) > 0 else "#10b981"), unsafe_allow_html=True)



def display_list_field(label: str, records: list[EvidenceRecord], field_name: str, state: PatientState):
    st.write(f"#### {label}")
    conflict = next((c for c in state.conflicts if c.field == field_name), None)
    if conflict:
        st.error("MISSING - CLINICIAN REVIEW REQUIRED")
        st.caption(f"**Reason:** Conflicting values detected: {', '.join(conflict.values)}")
        with st.expander("View Conflicting Evidence"):
            for src in conflict.sources:
                st.write(f"- Page {src.page}: \"{src.evidence_text}\"")
        return
        
    if not records:
        st.info("None recorded")
        return
        
    for r in records:
        if r.confidence == "low":
            st.warning("MISSING - CLINICIAN REVIEW REQUIRED")
            st.caption(f"**Reason:** Low confidence value '{r.value}' extracted on page {r.page}.")
        else:
            st.write(f"- {r.value}")
            
    with st.expander("View Evidence"):
        for r in records:
            st.write(f"- **{r.value}**: {r.source_document} page {r.page} (Confidence: {r.confidence.upper()})")
            st.write(f"  *\"{r.evidence_text}\"*")

def render_field_section(label: str, record: EvidenceRecord | None, field_name: str):
    st.markdown(f"**{label}**")
    conflict = next((c for c in state.conflicts if c.field == field_name), None)
    if conflict:
        st.error("MISSING - CLINICIAN REVIEW REQUIRED")
        st.caption(f"**Reason:** Conflicting values detected: {', '.join(conflict.values)}")
        with st.expander("View Evidence"):
            for src in conflict.sources:
                st.write(f"- Page {src.page} ({src.document_type.value if hasattr(src.document_type, 'value') else str(src.document_type)}): \"{src.evidence_text}\" (Confidence: {src.confidence})")
        return
        
    if not record:
        st.warning("MISSING - CLINICIAN REVIEW REQUIRED")
        st.caption(f"**Reason:** No {label.lower()} evidence found.")
        return
        
    if record.confidence == "low":
        st.warning("MISSING - CLINICIAN REVIEW REQUIRED")
        st.caption(f"**Reason:** Low-confidence extraction on page {record.page}.")
        with st.expander("View Evidence"):
            st.write(f"Value: **{record.value}**")
            st.write(f"Source: {record.source_document} page {record.page}")
            st.write(f"Evidence text: \"{record.evidence_text}\"")
            trust = getattr(record, "trust_score", None)
            just = getattr(record, "justification", None)
            if trust is not None:
                st.write(f"**Trust Score:** {trust}")
            if just:
                st.write(f"**Justification:** {just}")
        return
        
    st.write(record.value)
    with st.expander("View Evidence"):
        st.write(f"Source: {record.source_document} page {record.page} (Type: {record.document_type.value if hasattr(record.document_type, 'value') else str(record.document_type)})")
        st.write(f"Evidence text: \"{record.evidence_text}\"")
        st.write(f"Confidence: {record.confidence.upper()}")
        trust = getattr(record, "trust_score", None)
        just = getattr(record, "justification", None)
        if trust is not None:
            st.write(f"**Trust Score:** {trust}")
        if just:
            st.write(f"**Justification:** {just}")

# ----------------- Tabs Rendering -----------------

tabs = st.tabs(["Summary Draft", "Evidence Viewer", "Medication Reconciliation", "Conflicts", "Escalations", "Agent Trace", "Learning Metrics"])

with tabs[0]:
    if not state or not state.summary_json:
        st.info("Upload or create a sample PDF, then run the agent.")
    else:
        # Render Professional Clinician Dashboard
        
        # 1. Clinician Alerts
        st.write("### Clinician Alerts & Warnings")
        warning_statuses = {}
        
        # Identity Card
        pid_entry = state.demographics.get("patient_id")
        pid_conflict = next((c for c in state.conflicts if c.field == "patient_id"), None)
        if pid_conflict:
            warning_statuses["identity"] = ("red", "Identity Uncertain", "Multiple conflicting patient IDs were found in the document.")
        elif not pid_entry or not pid_entry.get("value"):
            warning_statuses["identity"] = ("red", "Identity Uncertain", "Patient ID could not be extracted.")
        elif any(ev.get("confidence") == "low" for ev in pid_entry.get("evidence", [])):
            warning_statuses["identity"] = ("yellow", "Identity Uncertain", "Patient ID was extracted with low confidence.")
        else:
            warning_statuses["identity"] = ("green", "Identity Verified", f"Patient ID: {pid_entry['value']}")
            
        # Diagnosis Card
        pdx_conflict = next((c for c in state.conflicts if c.field == "principal_diagnosis"), None)
        if pdx_conflict:
            warning_statuses["diagnosis"] = ("red", "Diagnosis Conflict", "Multiple conflicting principal diagnoses were found.")
        elif not state.principal_diagnosis:
            warning_statuses["diagnosis"] = ("red", "Missing Diagnosis", "No principal diagnosis found or supported by high-confidence evidence.")
        elif state.principal_diagnosis.confidence == "low":
            warning_statuses["diagnosis"] = ("yellow", "Missing Diagnosis", "Principal diagnosis was extracted with low confidence.")
        else:
            warning_statuses["diagnosis"] = ("green", "Diagnosis Complete", f"Principal Diagnosis: {state.principal_diagnosis.value}")
            
        # Date Card
        adm_conflict = next((c for c in state.conflicts if c.field == "admission_date"), None)
        dis_conflict = next((c for c in state.conflicts if c.field == "discharge_date"), None)
        if adm_conflict or dis_conflict:
            warning_statuses["dates"] = ("red", "Date Conflict", "Conflicting admission/discharge dates detected.")
        elif not state.admission_date and not state.discharge_date:
            warning_statuses["dates"] = ("red", "Missing Dates", "Admission and discharge dates are missing.")
        elif not state.admission_date or not state.discharge_date:
            warning_statuses["dates"] = ("yellow", "Missing Dates", "Admission or discharge date is missing.")
        elif state.admission_date.confidence == "low" or state.discharge_date.confidence == "low":
            warning_statuses["dates"] = ("yellow", "Missing Dates", "Admission or discharge date has low confidence evidence.")
        else:
            warning_statuses["dates"] = ("green", "Dates Complete", f"Adm: {state.admission_date.value} | Dis: {state.discharge_date.value}")
            
        # Diagnosis Conflict Card
        all_dx_conflicts = [c for c in state.conflicts if "diagnosis" in c.field.lower()]
        if all_dx_conflicts:
            if any(c.field == "principal_diagnosis" for c in all_dx_conflicts):
                warning_statuses["conflict"] = ("red", "Diagnosis Conflict", "Critical conflict in principal diagnosis.")
            else:
                warning_statuses["conflict"] = ("yellow", "Diagnosis Conflict", "Conflict detected in secondary diagnoses.")
        else:
            warning_statuses["conflict"] = ("green", "No Conflicts", "No diagnosis conflicts detected.")

        cols = st.columns(4)
        statuses_dict = {}
        for idx, (key, (color, title, desc)) in enumerate(warning_statuses.items()):
            statuses_dict[key] = color
            with cols[idx]:
                st.markdown(get_card_html(title, color, desc), unsafe_allow_html=True)
                
        # 2. KPI Cards
        st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
        draw_kpi_cards(state, statuses_dict)
        st.markdown("<hr style='border-top: 1px solid rgba(255,255,255,0.15); margin-top: 25px; margin-bottom: 25px;'>", unsafe_allow_html=True)
        
        # 3. Clinical Sections
        st.write("## Clinical Discharge Summary Details")
        
        # Section 1: Patient Demographics
        st.write("### 1. Patient Demographics")
        
        age_val = state.demographics.get("age", {}).get("value", "MISSING")
        gender_val = state.demographics.get("gender", {}).get("value", "MISSING")
        pid_val = state.demographics.get("patient_id", {}).get("value", "MISSING")
        
        st.write(f"**Patient ID:** {pid_val} | **Age:** {age_val} | **Gender:** {gender_val}")
        with st.expander("View Demographics Evidence"):
            for field in ["age", "gender", "patient_id"]:
                entry = state.demographics.get(field)
                if entry:
                    st.write(f"- **{field.upper()}**: {entry.get('value')}")
                    for ev in entry.get("evidence", []):
                        st.write(f"  Source: {ev.get('source_document')} page {ev.get('page')} | Text: \"{ev.get('evidence_text')}\"")
                        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 2: Admission Info
        st.write("### 2. Admission Information")
        c_adm, c_dis = st.columns(2)
        with c_adm:
            render_field_section("Admission Date", state.admission_date, "admission_date")
        with c_dis:
            render_field_section("Discharge Date", state.discharge_date, "discharge_date")
            
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 3: Diagnoses
        st.write("### 3. Diagnoses")
        render_field_section("Principal Diagnosis", state.principal_diagnosis, "principal_diagnosis")
        display_list_field("Secondary Diagnoses", state.secondary_diagnoses, "secondary_diagnosis", state)
        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 4: Hospital Course
        st.write("### 4. Hospital Course")
        render_field_section("Hospital Course Summary", state.hospital_course, "hospital_course")
        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 5: Procedures
        display_list_field("5. Procedures", state.procedures, "procedure", state)
        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 6: Medications
        st.write("### 6. Medications")
        
        c_med1, c_med2 = st.columns(2)
        with c_med1:
            st.write("#### Admission Medications")
            if state.admission_medications:
                adm_med_data = []
                for m in state.admission_medications:
                    p_num = m.evidence[0].page if m.evidence else "N/A"
                    adm_med_data.append({
                        "Name": m.name,
                        "Dose": m.dose or "-",
                        "Frequency": m.frequency or "-",
                        "Route": m.route or "-",
                        "Page": p_num
                    })
                st.dataframe(pd.DataFrame(adm_med_data), width="stretch")
            else:
                st.info("No admission medications recorded.")
                
        with c_med2:
            st.write("#### Discharge Medications")
            if state.discharge_medications:
                dis_med_data = []
                for m in state.discharge_medications:
                    p_num = m.evidence[0].page if m.evidence else "N/A"
                    dis_med_data.append({
                        "Name": m.name,
                        "Dose": m.dose or "-",
                        "Frequency": m.frequency or "-",
                        "Route": m.route or "-",
                        "Page": p_num
                    })
                st.dataframe(pd.DataFrame(dis_med_data), width="stretch")
            else:
                st.info("No discharge medications recorded.")
                
        st.write("#### Medication Reconciliation Summary")
        reconciliation = state.medication_reconciliation
        reconciled_changes = []
        for c in reconciliation.added:
            reconciled_changes.append({"Type": "ADDED", "Medication": c.medication, "Details": f"Dose: {c.after.dose if c.after else '-'} | Freq: {c.after.frequency if c.after else '-'}", "Requires Review": "Yes" if c.requires_review else "No"})
        for c in reconciliation.removed:
            reconciled_changes.append({"Type": "REMOVED", "Medication": c.medication, "Details": f"Dose: {c.before.dose if c.before else '-'} | Freq: {c.before.frequency if c.before else '-'}", "Requires Review": "Yes" if c.requires_review else "No"})
        for c in reconciliation.modified:
            reconciled_changes.append({"Type": "MODIFIED", "Medication": c.medication, "Details": f"Dose: {c.after.dose if c.after else '-'} | Freq: {c.after.frequency if c.after else '-'}", "Requires Review": "Yes" if c.requires_review else "No"})
        for c in reconciliation.unexplained:
            reconciled_changes.append({"Type": "UNEXPLAINED", "Medication": c.medication, "Details": "-", "Requires Review": "Yes"})
            
        if reconciled_changes:
            st.dataframe(pd.DataFrame(reconciled_changes), width="stretch")
        else:
            st.info("No medication changes detected.")
            
        with st.expander("View Medications Evidence"):
            st.write("**Admission Medications Evidence:**")
            for m in state.admission_medications:
                for ev in m.evidence:
                    st.write(f"- {m.name}: page {ev.page} | Text: \"{ev.evidence_text}\"")
            st.write("**Discharge Medications Evidence:**")
            for m in state.discharge_medications:
                for ev in m.evidence:
                    st.write(f"- {m.name}: page {ev.page} | Text: \"{ev.evidence_text}\"")
                    
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 7: Follow-up
        display_list_field("7. Follow-Up Instructions", state.follow_up, "follow_up", state)
        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 8: Pending results
        display_list_field("8. Pending Results", state.pending_results, "pending_result", state)
        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 9: Discharge Condition
        st.write("### 9. Discharge Condition")
        render_field_section("Discharge Condition Status", state.discharge_condition, "discharge_condition")
        
        st.markdown("<hr style='border-top: 1px dashed rgba(255,255,255,0.1); margin-top: 15px; margin-bottom: 15px;'>", unsafe_allow_html=True)
        
        # Section 10: Escalations
        st.write("### 10. Escalations")
        if state.escalations:
            for esc in state.escalations:
                color = "#ef4444" if esc.priority in ["urgent", "critical"] else "#fbbf24"
                st.markdown(f"""
                <div style="
                    border-left: 4px solid {color};
                    padding-left: 10px;
                    margin-bottom: 8px;
                ">
                    <strong>{esc.priority.upper()}:</strong> {esc.reason} <span style="color:#94a3b8; font-size:0.8rem;">({esc.created_at.strftime('%Y-%m-%d %H:%M:%S')})</span>
                </div>
                """, unsafe_allow_html=True)
                if esc.evidence:
                    with st.expander("View Escalation Evidence"):
                        for ev in esc.evidence:
                            st.write(f"- Page {ev.page}: \"{ev.evidence_text}\"")
        else:
            st.success("No escalations flagged.")
            
        st.markdown("<hr style='border-top: 1px solid rgba(255,255,255,0.15); margin-top: 25px; margin-bottom: 25px;'>", unsafe_allow_html=True)
        
        # Download buttons
        c_btn1, c_btn2 = st.columns(2)
        with c_btn1:
            st.download_button("Download JSON Draft", state.summary_json.model_dump_json(indent=2), file_name=f"{state.patient_id}_summary.json", width="stretch")
        with c_btn2:
            st.download_button("Download PDF Draft", _pdf_bytes(state.summary_report or ""), file_name=f"{state.patient_id}_summary.pdf", width="stretch")
            
        if st.session_state.review:
            st.subheader("Simulated Doctor Review Proposed Changes")
            change_log = st.session_state.review.change_log
            if change_log:
                st.dataframe(pd.DataFrame(change_log), width="stretch")
            else:
                st.info("No changes proposed by doctor review.")

with tabs[1]:
    if state:
        df = _state_to_evidence_df(state)
        st.dataframe(df[["field", "value", "source_document", "page", "evidence_text", "confidence"]] if not df.empty else df, width="stretch")

with tabs[2]:
    if state:
        recon = state.medication_reconciliation
        st.subheader("Medication Reconciliation Report")
        for title, changes in [
            ("Added Medications", recon.added),
            ("Removed Medications", recon.removed),
            ("Modified Medications", recon.modified),
            ("Unexplained Changes", recon.unexplained)
        ]:
            st.write(f"### {title}")
            if not changes:
                st.write("*No changes detected.*")
            else:
                change_data = []
                for c in changes:
                    change_data.append({
                        "Medication": c.medication,
                        "Rationale": c.rationale or "Not documented",
                        "Requires Review": "Yes" if c.requires_review else "No"
                    })
                st.dataframe(pd.DataFrame(change_data), width="stretch")

with tabs[3]:
    if state:
        if not state.conflicts:
            st.success("No clinical conflicts detected.")
        else:
            st.subheader("Clinical Conflicts Mapped")
            for conflict in state.conflicts:
                with st.container():
                    st.markdown(f"#### Field: `{conflict.field}` (Severity: **{conflict.severity.upper()}**)")
                    st.markdown(f"**Resolution Recommendation:** {conflict.recommendation}")
                    st.markdown("**Conflicting Values:**")
                    for val in conflict.values:
                        st.write(f"- {val}")
                    with st.expander("View Conflicting Evidence Sources"):
                        for src in conflict.sources:
                            st.markdown(f"**Source Page {src.page} ({src.document_type.value if hasattr(src.document_type, 'value') else str(src.document_type)}):**")
                            st.write(f"- Value: `{src.value}`")
                            st.write(f"- Evidence text: \"*{src.evidence_text}*\"")
                    st.markdown("<hr style='margin:10px 0;'>", unsafe_allow_html=True)

with tabs[4]:
    if state:
        if not state.escalations:
            st.success("No clinician review escalations generated.")
        else:
            st.subheader("Clinician Escalations")
            for escalation in state.escalations:
                with st.container():
                    esc_color = "#ef4444" if escalation.priority in ["urgent", "critical"] else "#fbbf24"
                    st.markdown(f"""
                    <div style="
                        background-color: rgba(255,255,255,0.05);
                        border-left: 5px solid {esc_color};
                        padding: 12px;
                        border-radius: 4px;
                        margin-bottom: 12px;
                    ">
                        <strong style="font-size: 1.1rem; color: {esc_color};">{escalation.priority.upper()}:</strong> {escalation.reason}
                    </div>
                    """, unsafe_allow_html=True)
                    if escalation.evidence:
                        with st.expander("View Escalation Evidence"):
                            for ev in escalation.evidence:
                                st.write(f"- Page {ev.page} ({ev.document_type.value if hasattr(ev.document_type, 'value') else str(ev.document_type)}): \"{ev.evidence_text}\"")

with tabs[5]:
    if state:
        for step in state.trace:
            with st.expander(f"Step {step.step}: {step.selected_tool}"):
                st.write("Goal", step.goal)
                st.write("Input", step.input)
                st.write("Output", step.output)
                st.write("Decision", step.decision)
                st.write("Duration", step.duration)
                st.write("Success", step.success)

with tabs[6]:
    memory = CorrectionMemory()
    st.subheader("Correction Memory")
    st.json(memory.items)
    eval_path = Path("outputs/evaluation.csv")
    if eval_path.exists():
        df = pd.read_csv(eval_path)
        st.line_chart(df.set_index("iteration")[["reward", "edit_distance", "section_accuracy", "evidence_coverage", "completeness"]])
    curve = Path("app/evaluation/improvement_curve.png")
    if curve.exists():
        st.image(str(curve))
