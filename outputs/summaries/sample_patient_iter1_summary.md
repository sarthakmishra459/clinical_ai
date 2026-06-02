# DRAFT FOR CLINICIAN REVIEW ONLY

## Patient Demographics
{'patient_id': {'value': 'Poot', 'evidence': [{'id': '4ab7e2b6d3cc', 'value': 'Poot', 'source_document': 'sample_patient.pdf', 'page': 1, 'evidence_text': 'MRN: Poot', 'confidence': 'high', 'field': 'patient_id', 'document_type': <DocumentType.UNKNOWN: 'unknown'>, 'justification': None, 'trust_score': None}]}}

## Admission Date
2026-01-02
Evidence: sample_patient.pdf p.2

## Discharge Date
2026-01-05
Evidence: sample_patient.pdf p.6

## Principal Diagnosis
MISSING - CLINICIAN REVIEW REQUIRED
Evidence: No supporting evidence

## Hospital Course
Patient was treated with IV ceftriaxone for suspected urinary tract infection. Fever improved Pending Results: Urine culture final sensitivities pending.
Evidence: sample_patient.pdf p.3

## Discharge Condition
Stable
Evidence: sample_patient.pdf p.6

## Allergies
Penicillin
Evidence: sample_patient.pdf p.2

## Medications
Admission: 3 item(s)
Discharge: 4 item(s)

## Medication Changes
{'added': [{'kind': 'added', 'medication': 'Nitrofurantoin 100 mg', 'before': None, 'after': {'name': 'Nitrofurantoin 100 mg', 'dose': None, 'frequency': 'bid', 'duration': None, 'route': None, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-0', 'value': 'Nitrofurantoin 100 mg bid', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Nitrofurantoin 100 mg bid', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}]}, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-0', 'value': 'Nitrofurantoin 100 mg bid', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Nitrofurantoin 100 mg bid', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}], 'requires_review': True}, {'kind': 'added', 'medication': 'Warfarin 5 mg', 'before': None, 'after': {'name': 'Warfarin 5 mg', 'dose': None, 'frequency': 'daily', 'duration': None, 'route': None, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-2', 'value': 'Warfarin 5 mg daily', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Warfarin 5 mg daily', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}]}, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-2', 'value': 'Warfarin 5 mg daily', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Warfarin 5 mg daily', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}], 'requires_review': True}], 'removed': [{'kind': 'removed', 'medication': 'Admission', 'before': {'name': 'Admission', 'dose': None, 'frequency': None, 'duration': None, 'route': None, 'rationale': None, 'evidence': [{'id': 'admission-med-2-0', 'value': 'Admission Date: 01/02/2026', 'source_document': 'sample_patient.pdf', 'page': 2, 'evidence_text': 'Admission Date: 01/02/2026', 'confidence': 'medium', 'field': 'admission_medications', 'document_type': <DocumentType.ADMISSION_RECORD: 'admission_record'>, 'justification': None, 'trust_score': None}]}, 'after': None, 'rationale': None, 'evidence': [{'id': 'admission-med-2-0', 'value': 'Admission Date: 01/02/2026', 'source_document': 'sample_patient.pdf', 'page': 2, 'evidence_text': 'Admission Date: 01/02/2026', 'confidence': 'medium', 'field': 'admission_medications', 'document_type': <DocumentType.ADMISSION_RECORD: 'admission_record'>, 'justification': None, 'trust_score': None}], 'requires_review': True}], 'modified': [], 'unexplained': [{'kind': 'added', 'medication': 'Nitrofurantoin 100 mg', 'before': None, 'after': {'name': 'Nitrofurantoin 100 mg', 'dose': None, 'frequency': 'bid', 'duration': None, 'route': None, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-0', 'value': 'Nitrofurantoin 100 mg bid', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Nitrofurantoin 100 mg bid', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}]}, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-0', 'value': 'Nitrofurantoin 100 mg bid', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Nitrofurantoin 100 mg bid', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}], 'requires_review': True}, {'kind': 'added', 'medication': 'Warfarin 5 mg', 'before': None, 'after': {'name': 'Warfarin 5 mg', 'dose': None, 'frequency': 'daily', 'duration': None, 'route': None, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-2', 'value': 'Warfarin 5 mg daily', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Warfarin 5 mg daily', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}]}, 'rationale': None, 'evidence': [{'id': 'discharge-med-5-2', 'value': 'Warfarin 5 mg daily', 'source_document': 'sample_patient.pdf', 'page': 5, 'evidence_text': 'Warfarin 5 mg daily', 'confidence': 'medium', 'field': 'discharge_medications', 'document_type': <DocumentType.MEDICATION_RECORD: 'medication_record'>, 'justification': None, 'trust_score': None}], 'requires_review': True}, {'kind': 'removed', 'medication': 'Admission', 'before': {'name': 'Admission', 'dose': None, 'frequency': None, 'duration': None, 'route': None, 'rationale': None, 'evidence': [{'id': 'admission-med-2-0', 'value': 'Admission Date: 01/02/2026', 'source_document': 'sample_patient.pdf', 'page': 2, 'evidence_text': 'Admission Date: 01/02/2026', 'confidence': 'medium', 'field': 'admission_medications', 'document_type': <DocumentType.ADMISSION_RECORD: 'admission_record'>, 'justification': None, 'trust_score': None}]}, 'after': None, 'rationale': None, 'evidence': [{'id': 'admission-med-2-0', 'value': 'Admission Date: 01/02/2026', 'source_document': 'sample_patient.pdf', 'page': 2, 'evidence_text': 'Admission Date: 01/02/2026', 'confidence': 'medium', 'field': 'admission_medications', 'document_type': <DocumentType.ADMISSION_RECORD: 'admission_record'>, 'justification': None, 'trust_score': None}], 'requires_review': True}]}

## Pending Results
Urine culture final sensitivities pending
Evidence: sample_patient.pdf p.3

## Conflicts
{'field': 'principal_diagnosis', 'values': ['Urinary Tract Infection', 'UTI'], 'sources': [{'id': 'dfb89feb80f3', 'value': 'Urinary Tract Infection', 'source_document': 'sample_patient.pdf', 'page': 6, 'evidence_text': 'Principal Diagnosis: Urinary Tract Infection', 'confidence': 'high', 'field': 'principal_diagnosis', 'document_type': <DocumentType.DISCHARGE_SUMMARY: 'discharge_summary'>, 'justification': None, 'trust_score': 0.0}, {'id': '71159defb1a0', 'value': 'UTI', 'source_document': 'sample_patient.pdf', 'page': 6, 'evidence_text': 'Discharge Diagnosis: UTI', 'confidence': 'high', 'field': 'principal_diagnosis', 'document_type': <DocumentType.DISCHARGE_SUMMARY: 'discharge_summary'>, 'justification': None, 'trust_score': 0.0}], 'severity': 'medium', 'recommendation': 'Do not resolve automatically. Escalate for clinician review.'}

## Escalations
ROUTINE: Missing or unsupported field: principal_diagnosis
URGENT: CONFLICT DETECTED in principal_diagnosis: Urinary Tract Infection, UTI
URGENT: Unexplained medication added: Nitrofurantoin 100 mg
URGENT: Unexplained medication added: Warfarin 5 mg
URGENT: Unexplained medication removed: Admission