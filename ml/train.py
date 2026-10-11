import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import json
from datetime import datetime, timezone
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


from ml.config import (
    DATA_FILE,
    MODEL_FILE,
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
    MODEL_VERSION,
)
from ml.evaluate import (
    compute_metrics,
    plot_confusion_matrices,
    plot_roc_curves,
    plot_feature_importances,
)
from ml.preprocessing import (
    build_preprocessor,
    validate_input_dataframe,
    get_transformed_feature_names,
)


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

    # Check target column
    if TARGET_COLUMN not in df.columns:
        raise ValueError(f"Target column '{TARGET_COLUMN}' not found in dataset!")

    class_counts = df[TARGET_COLUMN].value_counts().to_dict()
    normal_count = class_counts.get(0, 0)
    fraud_count = class_counts.get(1, 0)
    fraud_pct = (fraud_count / n_rows) * 100

    print("Class Distribution  :")
    print(f"  - Normal (0)      : {normal_count:,} ({100 - fraud_pct:.2f}%)")
    print(f"  - Fraud / Risk (1): {fraud_count:,} ({fraud_pct:.2f}%)")

    # Validate feature presence
    validate_input_dataframe(df, ALL_FEATURES)
    print(f"Features Verified   : {len(ALL_FEATURES)} input features confirmed valid.")
    print("========================================================\n")

    return df


def run_training_pipeline():
    # 1. Load and validate data
    df = load_and_validate_dataset(DATA_FILE)

    # 2. Separate features (X) and target (y) - verify no target leakage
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
    print(f"  - Stratified Ratio: {sum(y_train==1)/len(y_train):.4f} (train) vs {sum(y_test==1)/len(y_test):.4f} (test)\n")

    # 4. Build Preprocessor
    preprocessor = build_preprocessor()

    # 5. Model 1: Logistic Regression Baseline
    print("Training Model 1: Logistic Regression Baseline...")
    lr_pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "classifier",
                LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )
    lr_pipeline.fit(X_train, y_train)

    lr_preds = lr_pipeline.predict(X_test)
    lr_probs = lr_pipeline.predict_proba(X_test)[:, 1]
    lr_metrics = compute_metrics(y_test.values, lr_preds, lr_probs)

    # 6. Model 2: Random Forest Classifier
    print("Training Model 2: Random Forest Classifier...")
    # Rebuild a fresh preprocessor instance so there's no state contamination
    rf_preprocessor = build_preprocessor()
    rf_pipeline = Pipeline(
        steps=[
            ("preprocessor", rf_preprocessor),
            (
                "classifier",
                RandomForestClassifier(
                    n_estimators=100,
                    max_depth=12,
                    min_samples_split=5,
                    min_samples_leaf=2,
                    class_weight="balanced_subsample",
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    rf_pipeline.fit(X_train, y_train)

    rf_preds = rf_pipeline.predict(X_test)
    rf_probs = rf_pipeline.predict_proba(X_test)[:, 1]
    rf_metrics = compute_metrics(y_test.values, rf_preds, rf_probs)

    # 7. Model Comparison Table
    print("\n=========================================================================================")
    print("                           MODEL PERFORMANCE EVALUATION                                  ")
    print("=========================================================================================")
    print(f"{'Model':<22} | {'Accuracy':<8} | {'Precision':<9} | {'Recall':<8} | {'F1-Score':<8} | {'ROC-AUC':<8}")
    print("-----------------------+----------+-----------+----------+----------+---------")
    print(
        f"{'Logistic Regression':<22} | {lr_metrics['accuracy']:<8.4f} | "
        f"{lr_metrics['precision']:<9.4f} | {lr_metrics['recall']:<8.4f} | "
        f"{lr_metrics['f1_score']:<8.4f} | {lr_metrics['roc_auc']:<8.4f}"
    )
    print(
        f"{'Random Forest':<22} | {rf_metrics['accuracy']:<8.4f} | "
        f"{rf_metrics['precision']:<9.4f} | {rf_metrics['recall']:<8.4f} | "
        f"{rf_metrics['f1_score']:<8.4f} | {rf_metrics['roc_auc']:<8.4f}"
    )
    print("=========================================================================================\n")

    # Detailed Confusion Matrices
    print("CONFUSION MATRICES (Test Set N=1,500):")
    print("Logistic Regression:")
    print(f"  TN: {lr_metrics['confusion_matrix']['tn']}, FP: {lr_metrics['confusion_matrix']['fp']}")
    print(f"  FN: {lr_metrics['confusion_matrix']['fn']}, TP: {lr_metrics['confusion_matrix']['tp']}")
    print("Random Forest:")
    print(f"  TN: {rf_metrics['confusion_matrix']['tn']}, FP: {rf_metrics['confusion_matrix']['fp']}")
    print(f"  FN: {rf_metrics['confusion_matrix']['fn']}, TP: {rf_metrics['confusion_matrix']['tp']}")
    print()

    # 8. Model Selection Logic
    # In fraud detection, ROC-AUC, Recall, and F1-score are primary indicators.
    # Select the model with the higher ROC-AUC and balanced F1-score.
    if rf_metrics["roc_auc"] >= lr_metrics["roc_auc"] and rf_metrics["f1_score"] >= lr_metrics["f1_score"]:
        selected_model_name = "Random Forest Classifier"
        selected_pipeline = rf_pipeline
        selected_metrics = rf_metrics
        selection_rationale = (
            f"Random Forest achieved superior discriminative performance with ROC-AUC = {rf_metrics['roc_auc']:.4f} "
            f"(vs {lr_metrics['roc_auc']:.4f}) and F1-score = {rf_metrics['f1_score']:.4f} "
            f"(vs {lr_metrics['f1_score']:.4f}), effectively capturing non-linear interactions between "
            "loan-to-income ratios, debt burden, and velocity signals."
        )
    else:
        selected_model_name = "Logistic Regression"
        selected_pipeline = lr_pipeline
        selected_metrics = lr_metrics
        selection_rationale = (
            f"Logistic Regression achieved better overall performance with ROC-AUC = {lr_metrics['roc_auc']:.4f} "
            f"and F1-score = {lr_metrics['f1_score']:.4f}."
        )

    print(f"SELECTED FINAL MODEL: {selected_model_name}")
    print(f"Rationale: {selection_rationale}\n")

    # 9. Extract and Plot Feature Importances (from Random Forest)
    fitted_preprocessor = rf_pipeline.named_steps["preprocessor"]
    transformed_feature_names = get_transformed_feature_names(
        fitted_preprocessor, NUMERICAL_FEATURES, CATEGORICAL_FEATURES
    )
    rf_clf = rf_pipeline.named_steps["classifier"]
    feature_importances = rf_clf.feature_importances_

    # Sort and display feature importances
    sorted_idx = np.argsort(feature_importances)[::-1]
    print("RANDOM FOREST FEATURE IMPORTANCE:")
    for rank, idx in enumerate(sorted_idx[:10], start=1):
        print(f"  {rank:>2}. {transformed_feature_names[idx]:<28}: {feature_importances[idx]:.4f}")

    print("\n[EXPLAINABILITY DISCLAIMER]:")
    print(
        "Feature importance indicates how much the model relied on a feature for its predictions. "
        "It does NOT prove that the feature causes fraud.\n"
    )

    # 10. Generate and Save Visualizations
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(MODELS_DIR, exist_ok=True)

    cm_dict = {
        "Logistic Regression": lr_metrics["raw_cm"],
        "Random Forest": rf_metrics["raw_cm"],
    }
    plot_confusion_matrices(cm_dict)

    roc_dict = {
        "Logistic Regression": {
            "y_true": y_test.values,
            "y_prob": lr_probs,
            "roc_auc": lr_metrics["roc_auc"],
        },
        "Random Forest": {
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

    # 11. Serialize Final Selected Model Pipeline
    joblib.dump(selected_pipeline, MODEL_FILE)
    print(f"\nFinal model pipeline saved to: {MODEL_FILE}")

    # 12. Save Metadata JSON
    metadata = {
        "model_name": selected_model_name,
        "model_version": MODEL_VERSION,
        "dataset_filename": os.path.basename(DATA_FILE),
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
                "confusion_matrix": lr_metrics["confusion_matrix"],
            },
            "random_forest": {
                "accuracy": rf_metrics["accuracy"],
                "precision": rf_metrics["precision"],
                "recall": rf_metrics["recall"],
                "f1_score": rf_metrics["f1_score"],
                "roc_auc": rf_metrics["roc_auc"],
                "confusion_matrix": rf_metrics["confusion_matrix"],
            },
        },
        "risk_thresholds": {
            "LOW": f"risk_score < {RISK_THRESHOLD_LOW}",
            "MEDIUM": f"{RISK_THRESHOLD_LOW} <= risk_score < {RISK_THRESHOLD_HIGH}",
            "HIGH": f"risk_score >= {RISK_THRESHOLD_HIGH}",
        },
        "probability_calibration_notice": (
            "Logistic Regression produces continuous probability estimates that are suitable for "
            "converting to a prototype risk score. Probability calibration has not been independently "
            "validated in this prototype."
        ),
        "academic_notice": (
            "The ML model is trained and evaluated on synthetic data generated for prototype "
            "development. The results demonstrate technical feasibility and must not be "
            "interpreted as real-world fraud-detection performance."
        ),
    }


    with open(METADATA_FILE, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    print(f"Model metadata saved to: {METADATA_FILE}\n")

    return selected_model_name, lr_metrics, rf_metrics


if __name__ == "__main__":
    run_training_pipeline()
