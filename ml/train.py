import os
import sys
import hashlib
import json
from datetime import datetime, timezone
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import confusion_matrix

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.config import (
    DATA_FILE,
    MODEL_FILE,
    ANOMALY_MODEL_FILE,
    METADATA_FILE,
    RESULTS_DIR,
    MODELS_DIR,
    ALL_FEATURES,
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
    TARGET_COLUMN,
    RANDOM_STATE,
    TEST_SIZE,
    RISK_THRESHOLD_LOW,
    RISK_THRESHOLD_HIGH,
    COST_FALSE_NEGATIVE,
    COST_FALSE_POSITIVE,
    COST_TRUE_POSITIVE,
    COST_TRUE_NEGATIVE,
    MAX_REVIEW_CAPACITY_PCT,
    MODEL_VERSION,
)
from ml.evaluate import (
    compute_metrics,
    plot_confusion_matrices,
    plot_roc_curves,
    plot_feature_importances,
    plot_calibration_curve,
    run_external_validation,
)
from ml.preprocessing import (
    build_preprocessor,
    validate_input_dataframe,
    get_transformed_feature_names,
)
from ml.anomaly import train_anomaly_detector
from ml.fairness import run_fairness_audit
from ml.monitor import run_drift_monitoring


def compute_file_sha256(filepath: str) -> str:
    """Computes deterministic SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def load_and_validate_dataset(filepath: str) -> pd.DataFrame:
    """
    Loads dataset, checks schema, missing values, duplicates, and class distribution.
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Dataset not found at: {filepath}")

    df = pd.read_csv(filepath)
    n_rows, n_cols = df.shape
    missing_count = int(df.isnull().sum().sum())
    duplicate_count = int(df.duplicated().sum())

    print("\n========================================================")
    print("           DATASET PRE-TRAINING VALIDATION              ")
    print("========================================================")
    print(f"Dataset Shape       : {n_rows:,} rows, {n_cols} columns")
    print(f"Missing Values      : {missing_count}")
    print(f"Duplicate Rows      : {duplicate_count}")

    if TARGET_COLUMN not in df.columns:
        raise ValueError(f"Target column '{TARGET_COLUMN}' not found in dataset!")

    class_counts = df[TARGET_COLUMN].value_counts().to_dict()
    normal_count = class_counts.get(0, 0)
    fraud_count = class_counts.get(1, 0)
    fraud_pct = (fraud_count / n_rows) * 100

    print("Class Distribution  :")
    print(f"  - Normal (0)      : {normal_count:,} ({100 - fraud_pct:.2f}%)")
    print(f"  - Fraud / Risk (1): {fraud_count:,} ({fraud_pct:.2f}%)")

    validate_input_dataframe(df, ALL_FEATURES)
    print(f"Features Verified   : {len(ALL_FEATURES)} input features confirmed valid.")
    print("========================================================\n")

    return df


def optimize_cost_matrix_thresholds(
    y_true: np.ndarray,
    y_prob: np.ndarray,
) -> dict:
    """
    Finds optimal decision boundaries minimizing expected operational costs:
      Cost = FN * Cost(FN) + FP * Cost(FP) + TP * Cost(TP) + TN * Cost(TN)
    """
    thresholds = np.linspace(0.05, 0.95, 91)
    costs = []

    for t in thresholds:
        y_pred = (y_prob >= t).astype(int)
        cm = confusion_matrix(y_true, y_pred)
        tn, fp, fn, tp = cm.ravel()
        total_cost = (
            (fn * COST_FALSE_NEGATIVE)
            + (fp * COST_FALSE_POSITIVE)
            + (tp * COST_TRUE_POSITIVE)
            + (tn * COST_TRUE_NEGATIVE)
        )
        costs.append(total_cost)

    best_idx = int(np.argmin(costs))
    optimal_t = float(thresholds[best_idx])
    min_cost = float(costs[best_idx])

    # Threshold Low: Safe cutoff for automated green-channel approvals (score < low)
    # Threshold High: Boundary for high-risk / manual investigation (score >= high)
    t_low = float(np.clip(optimal_t * 0.70, 0.20, 0.35))
    t_high = float(np.clip(optimal_t * 1.25, 0.60, 0.75))

    threshold_low_score = int(round(t_low * 100.0))
    threshold_high_score = int(round(t_high * 100.0))

    print("\nCOST MATRIX OPTIMIZATION:")
    print(f"  - Cost(FN - Missed Fraud)   : INR {COST_FALSE_NEGATIVE:,.2f}")
    print(f"  - Cost(FP - Manual Review)  : INR {COST_FALSE_POSITIVE:,.2f}")
    print(f"  - Optimal Probability Cutoff: {optimal_t:.4f} (Min Cost: INR {min_cost:,.2f})")
    print(f"  - Calibrated Low Threshold  : {threshold_low_score} / 100")
    print(f"  - Calibrated High Threshold : {threshold_high_score} / 100\n")

    return {
        "cost_false_negative_inr": COST_FALSE_NEGATIVE,
        "cost_false_positive_inr": COST_FALSE_POSITIVE,
        "cost_true_positive_inr": COST_TRUE_POSITIVE,
        "cost_true_negative_inr": COST_TRUE_NEGATIVE,
        "optimal_probability_threshold": round(optimal_t, 4),
        "min_total_cost_inr": round(min_cost, 2),
        "threshold_low": threshold_low_score,
        "threshold_high": threshold_high_score,
    }


def run_training_pipeline():
    # 1. Load and validate data
    df = load_and_validate_dataset(DATA_FILE)

    # 2. Separate features (X) and target (y)
    X = df[ALL_FEATURES].copy()
    y = df[TARGET_COLUMN].copy()
    assert TARGET_COLUMN not in X.columns, "CRITICAL ERROR: Target leakage detected in features!"

    # 3. Stratified Train/Test Split (80% train, 20% test)
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=TEST_SIZE,
        stratify=y,
        random_state=RANDOM_STATE,
    )

    print("TRAIN / TEST DATA SPLIT:")
    print(f"  - Training Set    : {len(X_train):,} samples (Normal: {sum(y_train==0):,}, Fraud: {sum(y_train==1):,})")
    print(f"  - Test Set        : {len(X_test):,} samples (Normal: {sum(y_test==0):,}, Fraud: {sum(y_test==1):,})")

    # 4. Train Unsupervised Behavioral Anomaly Model (Isolation Forest)
    print("\nTraining Behavioral Anomaly Detector (Isolation Forest)...")
    train_anomaly_detector(df)

    # 5. Model 1: Calibrated Logistic Regression Baseline
    print("Training Model 1: Calibrated Logistic Regression Baseline...")
    lr_base = LogisticRegression(
        max_iter=1000,
        class_weight="balanced",
        random_state=RANDOM_STATE,
    )
    lr_pipeline = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            ("classifier", CalibratedClassifierCV(estimator=lr_base, method="sigmoid", cv=5)),
        ]
    )
    lr_pipeline.fit(X_train, y_train)

    lr_probs = lr_pipeline.predict_proba(X_test)[:, 1]
    lr_preds = (lr_probs >= 0.50).astype(int)
    lr_metrics = compute_metrics(y_test.values, lr_preds, lr_probs)

    # 6. Model 2: Calibrated Random Forest Classifier
    print("Training Model 2: Calibrated Random Forest Classifier...")
    rf_base = RandomForestClassifier(
        n_estimators=100,
        max_depth=12,
        min_samples_split=5,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    # Fit base RF to get feature importances
    rf_feature_pipeline = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            ("classifier", rf_base),
        ]
    )
    rf_feature_pipeline.fit(X_train, y_train)

    # Calibrated RF for probabilistic output
    rf_pipeline = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            ("classifier", CalibratedClassifierCV(estimator=rf_base, method="sigmoid", cv=5)),
        ]
    )
    rf_pipeline.fit(X_train, y_train)

    rf_probs = rf_pipeline.predict_proba(X_test)[:, 1]
    rf_preds = (rf_probs >= 0.50).astype(int)
    rf_metrics = compute_metrics(y_test.values, rf_preds, rf_probs)

    # 7. Model Comparison Table
    print("\n=========================================================================================================")
    print("                           MODEL PERFORMANCE EVALUATION (CALIBRATED)                                     ")
    print("=========================================================================================================")
    print(f"{'Model':<24} | {'Accuracy':<8} | {'Precision':<9} | {'Recall':<8} | {'F1-Score':<8} | {'ROC-AUC':<8} | {'Brier':<8}")
    print("-------------------------+----------+-----------+----------+----------+----------+---------")
    print(
        f"{'Logistic Regression':<24} | {lr_metrics['accuracy']:<8.4f} | "
        f"{lr_metrics['precision']:<9.4f} | {lr_metrics['recall']:<8.4f} | "
        f"{lr_metrics['f1_score']:<8.4f} | {lr_metrics['roc_auc']:<8.4f} | {lr_metrics['brier_score']:<8.4f}"
    )
    print(
        f"{'Random Forest (Calib)':<24} | {rf_metrics['accuracy']:<8.4f} | "
        f"{rf_metrics['precision']:<9.4f} | {rf_metrics['recall']:<8.4f} | "
        f"{rf_metrics['f1_score']:<8.4f} | {rf_metrics['roc_auc']:<8.4f} | {rf_metrics['brier_score']:<8.4f}"
    )
    print("=========================================================================================================\n")

    # 8. Model Selection Logic
    if rf_metrics["roc_auc"] >= lr_metrics["roc_auc"] and rf_metrics["f1_score"] >= lr_metrics["f1_score"]:
        selected_model_name = "Calibrated Random Forest Classifier"
        selected_pipeline = rf_pipeline
        selected_metrics = rf_metrics
        selected_probs = rf_probs
        selection_rationale = (
            f"Calibrated Random Forest achieved superior discriminative performance with ROC-AUC = {rf_metrics['roc_auc']:.4f} "
            f"and F1-score = {rf_metrics['f1_score']:.4f} (Brier score = {rf_metrics['brier_score']:.4f})."
        )
    else:
        selected_model_name = "Calibrated Logistic Regression"
        selected_pipeline = lr_pipeline
        selected_metrics = lr_metrics
        selected_probs = lr_probs
        selection_rationale = (
            f"Calibrated Logistic Regression achieved better calibrated performance with ROC-AUC = {lr_metrics['roc_auc']:.4f} "
            f"and Brier score = {lr_metrics['brier_score']:.4f}."
        )

    print(f"SELECTED FINAL MODEL: {selected_model_name}")
    print(f"Rationale: {selection_rationale}\n")

    # 9. Cost Matrix Threshold Optimization
    cost_opt = optimize_cost_matrix_thresholds(y_test.values, selected_probs)

    # 10. Extract Feature Importances
    fitted_preprocessor = rf_feature_pipeline.named_steps["preprocessor"]
    transformed_feature_names = get_transformed_feature_names(
        fitted_preprocessor, NUMERICAL_FEATURES, CATEGORICAL_FEATURES
    )
    rf_clf = rf_feature_pipeline.named_steps["classifier"]
    feature_importances = rf_clf.feature_importances_

    sorted_idx = np.argsort(feature_importances)[::-1]
    print("FEATURE IMPORTANCE (Gini Impurity Reduction):")
    for rank, idx in enumerate(sorted_idx[:10], start=1):
        print(f"  {rank:>2}. {transformed_feature_names[idx]:<28}: {feature_importances[idx]:.4f}")

    # 11. Visualizations
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(MODELS_DIR, exist_ok=True)

    cm_dict = {
        "Logistic Regression": lr_metrics["raw_cm"],
        "Random Forest (Calib)": rf_metrics["raw_cm"],
    }
    plot_confusion_matrices(cm_dict)

    roc_dict = {
        "Logistic Regression": {
            "y_true": y_test.values,
            "y_prob": lr_probs,
            "roc_auc": lr_metrics["roc_auc"],
        },
        "Random Forest (Calib)": {
            "y_true": y_test.values,
            "y_prob": rf_probs,
            "roc_auc": rf_metrics["roc_auc"],
        },
    }
    plot_roc_curves(roc_dict)

    plot_feature_importances(
        transformed_feature_names,
        feature_importances,
        top_n=12,
    )

    plot_calibration_curve(
        y_test.values,
        selected_probs,
        model_name=selected_model_name,
    )

    # 12. Serialize Model Pipeline
    joblib.dump(selected_pipeline, MODEL_FILE)
    print(f"Final calibrated model pipeline saved to: {MODEL_FILE}")

    # 13. Cryptographic Governance Hashes
    model_sha256 = compute_file_sha256(MODEL_FILE)
    dataset_sha256 = compute_file_sha256(DATA_FILE)
    anomaly_sha256 = compute_file_sha256(ANOMALY_MODEL_FILE) if os.path.exists(ANOMALY_MODEL_FILE) else ""

    print(f"\nMODEL GOVERNANCE HASHES:")
    print(f"  - Model File SHA-256    : {model_sha256}")
    print(f"  - Dataset SHA-256       : {dataset_sha256}")
    print(f"  - Anomaly Model SHA-256 : {anomaly_sha256}\n")

    # 14. Save Metadata JSON
    metadata = {
        "model_name": selected_model_name,
        "model_version": MODEL_VERSION,
        "model_hash": model_sha256,
        "dataset_filename": os.path.basename(DATA_FILE),
        "dataset_hash": dataset_sha256,
        "anomaly_model_hash": anomaly_sha256,
        "training_date": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_STATE,
        "features": {
            "numerical": NUMERICAL_FEATURES,
            "categorical": CATEGORICAL_FEATURES,
            "total_raw_features": len(ALL_FEATURES),
            "transformed_features": transformed_feature_names,
        },
        "train_test_split": {
            "total_samples": len(df),
            "train_samples": len(X_train),
            "test_samples": len(X_test),
            "train_fraud_prevalence": round(float(sum(y_train == 1) / len(y_train)), 4),
            "test_fraud_prevalence": round(float(sum(y_test == 1) / len(y_test)), 4),
        },
        "model_selection": {
            "selected_model": selected_model_name,
            "selection_rationale": selection_rationale,
        },
        "evaluation_metrics": {
            "logistic_regression": {
                "accuracy": lr_metrics["accuracy"],
                "precision": lr_metrics["precision"],
                "recall": lr_metrics["recall"],
                "f1_score": lr_metrics["f1_score"],
                "roc_auc": lr_metrics["roc_auc"],
                "brier_score": lr_metrics["brier_score"],
                "confusion_matrix": lr_metrics["confusion_matrix"],
            },
            "random_forest": {
                "accuracy": rf_metrics["accuracy"],
                "precision": rf_metrics["precision"],
                "recall": rf_metrics["recall"],
                "f1_score": rf_metrics["f1_score"],
                "roc_auc": rf_metrics["roc_auc"],
                "brier_score": rf_metrics["brier_score"],
                "confusion_matrix": rf_metrics["confusion_matrix"],
            },
        },
        "calibration": {
            "method": "sigmoid",
            "cv_folds": 5,
            "brier_score": selected_metrics["brier_score"],
        },
        "cost_matrix": cost_opt,
        "numeric_thresholds": {
            "threshold_low": cost_opt["threshold_low"],
            "threshold_high": cost_opt["threshold_high"],
            "optimal_probability": cost_opt["optimal_probability_threshold"],
        },
        "risk_thresholds": {
            "LOW": f"risk_score < {cost_opt['threshold_low']}",
            "MEDIUM": f"{cost_opt['threshold_low']} <= risk_score < {cost_opt['threshold_high']}",
            "HIGH": f"risk_score >= {cost_opt['threshold_high']}",
        },
        "disclaimer": (
            "The model is trained on a synthetic microfinance dataset calibrated to realistic Indian Rupee "
            "(INR) income and loan scales. Results demonstrate mathematical and system integrity."
        ),
    }

    with open(METADATA_FILE, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    print(f"Model metadata saved to: {METADATA_FILE}\n")

    # 15. Demographic Fairness Audit
    run_fairness_audit(df, threshold_high=cost_opt["threshold_high"])

    # 16. Drift Monitoring Baseline Check
    sample_eval = df.sample(n=min(1000, len(df)), random_state=42)
    run_drift_monitoring(sample_eval)

    # 17. External Validation on Held-Out Shifted Distribution
    run_external_validation(selected_pipeline)

    return selected_model_name, lr_metrics, rf_metrics


if __name__ == "__main__":
    run_training_pipeline()
