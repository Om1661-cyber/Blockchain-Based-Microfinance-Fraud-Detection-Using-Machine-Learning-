"""
Fair Lending & Algorithmic Fairness Audit Module
================================================
Evaluates model decisions across sensitive demographic slices:
  1. Age Bands: <25, 25-45, >45
  2. Employment Types: Salaried, Self-Employed, Daily Wage, Informal / Agriculture, Unemployed

Reports approval rates, positive rates, and false-positive rates (FPR) per group,
and evaluates adherence to the US EEOC / ECOA Four-Fifths (80%) Rule.
Saves comprehensive results to ml/results/fairness_report.json.
"""

import os
import sys
import json
from datetime import datetime, timezone
from typing import Dict, Any, List
import pandas as pd
import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.config import (
    DATA_FILE,
    FAIRNESS_REPORT_FILE,
    RISK_THRESHOLD_HIGH,
    RESULTS_DIR,
)
from ml.predict import get_model, predict_fraud_risk


def categorize_age_band(age: int) -> str:
    """Categorizes applicant age into demographic cohorts."""
    if age < 25:
        return "Young Adult (<25)"
    elif age <= 45:
        return "Prime Working Age (25-45)"
    else:
        return "Mature / Senior (>45)"


def run_fairness_audit(
    df: pd.DataFrame,
    threshold_high: float = RISK_THRESHOLD_HIGH,
    output_file: str = FAIRNESS_REPORT_FILE,
) -> Dict[str, Any]:
    """
    Computes fair lending metrics and disparate impact across cohorts.
    """
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    df_eval = df.copy()

    # If predictions are not already present, run inference
    if "predicted_risk_score" not in df_eval.columns:
        print("Running model inference to evaluate demographic fairness...")
        model = get_model()
        from ml.config import ALL_FEATURES
        probs = model.predict_proba(df_eval[ALL_FEATURES])[:, 1]
        df_eval["predicted_risk_score"] = probs * 100.0

    # Binary outcome: Approved if predicted risk < threshold_high
    df_eval["approved"] = (df_eval["predicted_risk_score"] < threshold_high).astype(int)
    # Fraud flag (positive class for detection)
    df_eval["flagged_fraud"] = (df_eval["predicted_risk_score"] >= threshold_high).astype(int)

    # Assign age cohort
    df_eval["age_cohort"] = df_eval["age"].apply(categorize_age_band)

    def evaluate_group_slice(column_name: str) -> Dict[str, Any]:
        group_metrics = {}
        for group_val, sub_df in df_eval.groupby(column_name):
            n = len(sub_df)
            approved = int(sub_df["approved"].sum())
            approval_rate = round(approved / n, 4) if n > 0 else 0.0

            flagged = int(sub_df["flagged_fraud"].sum())
            flag_rate = round(flagged / n, 4) if n > 0 else 0.0

            # False Positive Rate: Flagged as fraud among true non-fraud (label == 0)
            non_frauds = sub_df[sub_df["fraud_label"] == 0] if "fraud_label" in sub_df.columns else pd.DataFrame()
            if len(non_frauds) > 0:
                fp = int((non_frauds["flagged_fraud"] == 1).sum())
                fpr = round(fp / len(non_frauds), 4)
            else:
                fpr = 0.0

            group_metrics[str(group_val)] = {
                "sample_count": n,
                "approved_count": approved,
                "approval_rate": approval_rate,
                "fraud_flagged_rate": flag_rate,
                "false_positive_rate": fpr,
            }

        # Calculate Four-Fifths / Disparate Impact Ratio
        approval_rates = [v["approval_rate"] for v in group_metrics.values() if v["sample_count"] >= 30]
        if approval_rates:
            min_rate = min(approval_rates)
            max_rate = max(approval_rates)
            disparate_impact_ratio = round(min_rate / max_rate, 4) if max_rate > 0 else 1.0
        else:
            disparate_impact_ratio = 1.0

        adverse_impact_flag = disparate_impact_ratio < 0.80

        return {
            "group_metrics": group_metrics,
            "disparate_impact_ratio": disparate_impact_ratio,
            "adverse_impact_flagged": adverse_impact_flag,
            "four_fifths_threshold": 0.80,
            "status": "DISPARITY_DETECTED" if adverse_impact_flag else "PASS",
        }

    age_report = evaluate_group_slice("age_cohort")
    employment_report = evaluate_group_slice("employment_type")

    fairness_report = {
        "audit_timestamp": datetime.now(timezone.utc).isoformat(),
        "evaluation_samples": len(df_eval),
        "high_risk_threshold_evaluated": threshold_high,
        "age_fairness": age_report,
        "employment_fairness": employment_report,
        "overall_adverse_impact_warning": (
            age_report["adverse_impact_flagged"] or employment_report["adverse_impact_flagged"]
        ),
        "methodology": (
            "Four-Fifths (80%) Rule: Adverse impact is indicated if the approval rate of any demographic "
            "subgroup is less than 80% of the subgroup with the highest approval rate. "
            "Compliance standard: Equal Credit Opportunity Act (ECOA) Reg B / RBI fair lending guidelines."
        ),
    }

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(fairness_report, f, indent=2)

    print(f"\nFairness Audit Report written to: {output_file}")
    print(f"  - Age Cohort Disparate Impact Ratio       : {age_report['disparate_impact_ratio']} (Status: {age_report['status']})")
    print(f"  - Employment Disparate Impact Ratio       : {employment_report['disparate_impact_ratio']} (Status: {employment_report['status']})")
    print(f"  - Overall Adverse Impact Flag             : {fairness_report['overall_adverse_impact_warning']}\n")

    return fairness_report


if __name__ == "__main__":
    if not os.path.exists(DATA_FILE):
        print(f"Dataset not found at {DATA_FILE}. Run ml.generate_dataset first.")
        sys.exit(1)
    df_data = pd.read_csv(DATA_FILE)
    run_fairness_audit(df_data)
