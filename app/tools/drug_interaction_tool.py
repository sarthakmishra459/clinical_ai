from __future__ import annotations

from app.models.schemas import DrugInteraction, Medication


MOCK_INTERACTIONS = {
    frozenset({"warfarin", "ibuprofen"}): ("high", "Warfarin plus ibuprofen may increase bleeding risk."),
    frozenset({"lisinopril", "spironolactone"}): ("high", "ACE inhibitor plus spironolactone may increase hyperkalemia risk."),
    frozenset({"metformin", "contrast"}): ("medium", "Metformin around iodinated contrast may require renal review."),
}


def check_drug_interactions(medications: list[Medication]) -> list[DrugInteraction]:
    names = {med.name.lower() for med in medications}
    results: list[DrugInteraction] = []
    for pair, (severity, description) in MOCK_INTERACTIONS.items():
        if pair.issubset(names):
            results.append(
                DrugInteraction(
                    severity=severity,  # type: ignore[arg-type]
                    interaction=description,
                    recommendation="Flag for clinician medication safety review.",
                    medications=sorted(pair),
                )
            )
    if not results:
        results.append(DrugInteraction(severity="none", interaction="No mocked severe interaction detected.", recommendation="No action.", medications=sorted(names)))
    return results
