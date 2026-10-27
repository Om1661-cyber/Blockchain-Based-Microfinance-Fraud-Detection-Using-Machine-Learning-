"""
Model Drift & Feature Distribution Monitoring (PSI & KS Test)
=============================================================
Calculates Population Stability Index (PSI) and Kolmogorov-Smirnov (KS) statistics
comparing inference feature distributions against the training baseline.

Flags features exhibiting moderate (PSI >= 0.10) or critical (PSI >= 0.25) distribution drift.
Outputs report to ml/results/drift_report.json.
"""

import os
import sys
import json
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.config import (
    DATA_FILE,
    DRIFT_REPORT_FILE,
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
)


def calculate_psi(
    expected: np.ndarray,
    actual: np.ndarray,
    num_bins: int = 10,
    epsilon: float = 1e-4,
) -> float:
    """
    Computes Population Stability Index (PSI) between baseline (expected) and target (actual).
    Standard industry benchmarks:
      - PSI < 0.10  : No significant change (Stable)
      - 0.10 <= PSI < 0.25 : Moderate shift (Investigate)
      - PSI >= 0.25 : Significant drift (Retrain model)
    """
    expected = expected[~np.isnan(expected)]
    actual = actual[~np.isnan(actual)]

    if len(expected) == 0 or len(actual) == 0:
        return 0.0

    # Determine quantiles based on expected distribution
    percentiles = np.linspace(0, 100, num_bins + 1)
    bin_edges = np.percentile(expected, percentiles)
    # Ensure strictly increasing edges to avoid degenerate bins
    bin_edges[0] -= 1e-5
    bin_edges[-1] += 1e-5
    for i in range(1, len(bin_edges)):
        if bin_edges[i] <= bin_edges[i - 1]:
            bin_edges[i] = bin_edges[i - 1] + 1e-4

    expected_counts, _ = np.histogram(expected, bins=bin_edges)
    actual_counts, _ = np.histogram(actual, bins=bin_edges)

    expected_pct = expected_counts / len(expected)
    actual_pct = actual_counts / len(actual)

    # Apply epsilon smoothing
    expected_pct = np.clip(expected_pct, epsilon, None)
    actual_pct = np.clip(actual_pct, epsilon, None)

    # Renormalize
    expected_pct = expected_pct / expected_pct.sum()
    actual_pct = actual_pct / actual_pct.sum()

    psi_val = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
    return float(round(psi_val, 4))


def compute_ks_statistic(expected: np.ndarray, actual: np.ndarray) -> Tuple[float, float]:
    """
    Computes two-sample Kolmogorov-Smirnov test statistic.
    Uses scipy.stats.ks_2samp if available, otherwise computes empirical maximum distance.
    """
    try:
        from scipy.stats import ks_2samp
        res = ks_2samp(expected, actual)
        return float(round(res.statistic, 4)), float(round(res.pvalue, 6))
    except Exception:
        # Fallback empirical KS
        all_vals = np.sort(np.unique(np.concatenate([expected, actual])))
        cdf_exp = np.searchsorted(np.sort(expected), all_vals, side="right") / len(expected)
        cdf_act = np.searchsorted(np.sort(actual), all_vals, side="right") / len(actual)
        ks_stat = float(np.max(np.abs(cdf_exp - cdf_act)))
        return round(ks_stat, 4), 0.05


def run_drift_monitoring(
    inference_df: pd.DataFrame,
    baseline_filepath: str = DATA_FILE,
    output_filepath: str = DRIFT_REPORT_FILE,
) -> Dict[str, Any]:
    """
    Compares incoming inference feature distributions against baseline training dataset.
    """
    os.makedirs(os.path.dirname(output_filepath), exist_ok=True)
    if not os.path.exists(baseline_filepath):
        raise FileNotFoundError(f"Baseline dataset not found: {baseline_filepath}")

    baseline_df = pd.read_csv(baseline_filepath)
    feature_drift_results = {}
    moderate_drift_features = []
    severe_drift_features = []

    for feature in NUMERICAL_FEATURES:
        if feature in baseline_df.columns and feature in inference_df.columns:
            base_vals = baseline_df[feature].dropna().values
            curr_vals = inference_df[feature].dropna().values

            if len(curr_vals) == 0:
                continue

            psi = calculate_psi(base_vals, curr_vals)
            ks_stat, p_val = compute_ks_statistic(base_vals, curr_vals)

            if psi >= 0.25:
                status = "CRITICAL_DRIFT"
                severe_drift_features.append(feature)
            elif psi >= 0.10:
                status = "MODERATE_DRIFT"
                moderate_drift_features.append(feature)
            else:
                status = "STABLE"

            feature_drift_results[feature] = {
                "type": "numerical",
                "psi": psi,
                "ks_statistic": ks_stat,
                "ks_pvalue": p_val,
                "status": status,
            }

    # Categorical distribution drift (PSI on category proportions)
    for cat_feature in CATEGORICAL_FEATURES:
        if cat_feature in baseline_df.columns and cat_feature in inference_df.columns:
            all_cats = list(set(baseline_df[cat_feature].dropna().unique()).union(
                set(inference_df[cat_feature].dropna().unique())
            ))
            base_counts = baseline_df[cat_feature].value_counts(normalize=True).to_dict()
            curr_counts = inference_df[cat_feature].value_counts(normalize=True).to_dict()

            base_pct = np.array([base_counts.get(c, 1e-4) for c in all_cats])
            curr_pct = np.array([curr_counts.get(c, 1e-4) for c in all_cats])
            base_pct = base_pct / base_pct.sum()
            curr_pct = curr_pct / curr_pct.sum()

            cat_psi = float(round(np.sum((curr_pct - base_pct) * np.log(curr_pct / base_pct)), 4))
            status = "CRITICAL_DRIFT" if cat_psi >= 0.25 else ("MODERATE_DRIFT" if cat_psi >= 0.10 else "STABLE")
            if cat_psi >= 0.25:
                severe_drift_features.append(cat_feature)
            elif cat_psi >= 0.10:
                moderate_drift_features.append(cat_feature)

            feature_drift_results[cat_feature] = {
                "type": "categorical",
                "psi": cat_psi,
                "status": status,
            }

    drift_report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "baseline_samples": len(baseline_df),
        "inference_samples": len(inference_df),
        "features_evaluated": len(feature_drift_results),
        "feature_metrics": feature_drift_results,
        "moderate_drift_features": moderate_drift_features,
        "severe_drift_features": severe_drift_features,
        "overall_status": (
            "CRITICAL_DRIFT_DETECTED" if severe_drift_features
            else ("MODERATE_DRIFT_WARNING" if moderate_drift_features else "HEALTHY")
        ),
        "retraining_recommended": len(severe_drift_features) > 0,
    }

    with open(output_filepath, "w", encoding="utf-8") as f:
        json.dump(drift_report, f, indent=2)

    print(f"\nDrift Monitoring Report saved to: {output_filepath}")
    print(f"  - Overall System Status : {drift_report['overall_status']}")
    print(f"  - Features with Drift   : Severe={severe_drift_features}, Moderate={moderate_drift_features}\n")

    return drift_report


if __name__ == "__main__":
    if not os.path.exists(DATA_FILE):
        print(f"Baseline dataset missing: {DATA_FILE}")
        sys.exit(1)
    # Self-test using baseline dataset
    base = pd.read_csv(DATA_FILE)
    # Sample 1000 rows as mock incoming inference batch
    sample_batch = base.sample(n=min(1000, len(base)), random_state=123)
    run_drift_monitoring(sample_batch)
