from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from app.agents.learning_agent import update_learning_memory
from app.evaluation.metrics import compute_metrics
from app.evaluation.reviewer import simulate_doctor_review
from app.workflow import run_agent


def run_evaluation(pdf_paths: list[str], iterations: int = 3) -> pd.DataFrame:
    rows = []
    for iteration in range(1, iterations + 1):
        for pdf_path in pdf_paths:
            state = run_agent(pdf_path, patient_id=f"{Path(pdf_path).stem}_iter{iteration}")
            draft = state.summary_json.model_dump() if state.summary_json else {}
            review = simulate_doctor_review(draft)
            update_learning_memory(review)
            metrics = compute_metrics(review.draft, review.edited_draft)
            row = {"patient": Path(pdf_path).stem, "iteration": iteration, **metrics.model_dump()}
            rows.append(row)
    df = pd.DataFrame(rows)
    Path("outputs").mkdir(exist_ok=True)
    df.to_csv("outputs/evaluation.csv", index=False)
    save_improvement_curve(df)
    return df


def save_improvement_curve(df: pd.DataFrame, path: str = "app/evaluation/improvement_curve.png") -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(8, 4))
    if not df.empty:
        grouped = df.groupby("iteration")[["reward", "section_accuracy", "evidence_coverage", "completeness"]].mean()
        for column in grouped.columns:
            plt.plot(grouped.index, grouped[column], marker="o", label=column)
    plt.ylim(0, 1.05)
    plt.xlabel("Iteration")
    plt.ylabel("Score")
    plt.title("Learning and Review Improvement")
    if not df.empty:
        plt.legend(loc="lower right")
    plt.tight_layout()
    plt.savefig(path)
    plt.close()
