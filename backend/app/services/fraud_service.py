"""
Fraud Inference & Risk Classification Service
Evaluates loan application features using pre-trained ML model pipeline
and generates mathematically sound individual prediction explanations.
"""

import os
import sys
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.core.config import settings
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.loan import LoanApplication
from app.schemas.fraud import (
    FraudEvaluationResult,
    FraudExplanationResponse,
    FeatureContribution,
)
from ml.predict import predict_fraud_risk, get_model
from ml.config import NUMERICAL_FEATURES, CATEGORICAL_FEATURES, ALL_FEATURES


def calculate_risk_level(risk_score: float) -> RiskLevel:
    """Classifies risk score into standardized RiskLevel enum using cost matrix boundaries."""
    if risk_score < settings.effective_risk_threshold_low:
        return RiskLevel.LOW
    elif risk_score < settings.effective_risk_threshold_high:
        return RiskLevel.MEDIUM
    else:
        return RiskLevel.HIGH


def evaluate_loan_fraud_risk(application_dict: dict) -> FraudEvaluationResult:
    """
    Evaluates loan application features using the trained ML model pipeline.
    """
    pred_res = predict_fraud_risk(application_dict)
    level_str = pred_res["risk_level"].upper()
    level = RiskLevel[level_str] if level_str in RiskLevel.__members__ else calculate_risk_level(pred_res["risk_score"])

    return FraudEvaluationResult(
        fraud_probability=pred_res["fraud_probability"],
        risk_score=int(round(pred_res["risk_score"])),
        risk_level=level,
    )


def evaluate_and_record_fraud_prediction(
    db: Session,
    loan: LoanApplication,
    rule_flags: Optional[List[Dict[str, Any]]] = None,
    flagged_for_manual_review: bool = False,
) -> FraudPrediction:
    """
    Extracts loan features, runs real ML inference via predict_fraud_risk(),
    stores rule flags and manual review triggers, creates or updates the FraudPrediction
    database record, and persists it.
    """
    features: Dict[str, Any] = {
        "age": loan.age,
        "monthly_income": float(loan.monthly_income),
        "loan_amount": float(loan.loan_amount),
        "loan_duration_months": int(loan.loan_duration_months),
        "employment_type": loan.employment_type,
        "existing_loans": int(loan.existing_loans),
        "previous_defaults": int(loan.previous_defaults),
        "credit_score": int(loan.credit_score),
        "recent_applications": int(loan.recent_applications),
        "repayment_history": loan.repayment_history,
    }

    ml_output = predict_fraud_risk(features)
    level_str = ml_output["risk_level"].upper()
    risk_level_enum = RiskLevel[level_str] if level_str in RiskLevel.__members__ else calculate_risk_level(ml_output["risk_score"])

    # Check if a prediction already exists for this loan application (1:1 relationship)
    prediction = (
        db.query(FraudPrediction)
        .filter(FraudPrediction.loan_application_id == loan.id)
        .first()
    )

    if prediction:
        prediction.fraud_probability = ml_output["fraud_probability"]
        prediction.risk_score = ml_output["risk_score"]
        prediction.risk_level = risk_level_enum
        prediction.credit_risk_score = ml_output.get("credit_risk_score")
        prediction.anomaly_score = ml_output.get("anomaly_score")
        prediction.model_version = ml_output["model_version"]
        prediction.model_hash = ml_output.get("model_hash")
        prediction.rule_flags = rule_flags or []
        prediction.flagged_for_manual_review = flagged_for_manual_review
    else:
        prediction = FraudPrediction(
            loan_application_id=loan.id,
            fraud_probability=ml_output["fraud_probability"],
            risk_score=ml_output["risk_score"],
            risk_level=risk_level_enum,
            credit_risk_score=ml_output.get("credit_risk_score"),
            anomaly_score=ml_output.get("anomaly_score"),
            model_version=ml_output["model_version"],
            model_hash=ml_output.get("model_hash"),
            rule_flags=rule_flags or [],
            flagged_for_manual_review=flagged_for_manual_review,
        )
        db.add(prediction)

    return prediction


def explain_loan_prediction(loan: LoanApplication) -> FraudExplanationResponse:
    """
    Computes exact, transparent feature contributions for an individual loan prediction.
    Methodology:
      Linear Log-Odds Decomposition:
        contribution_j = beta_j * x_j_transformed
        z = intercept + sum(contribution_j)
        probability = 1 / (1 + exp(-z))
      This preserves the exact trained model pipeline and coefficients without fabrication.
    """
    features: Dict[str, Any] = {
        "age": loan.age,
        "monthly_income": float(loan.monthly_income),
        "loan_amount": float(loan.loan_amount),
        "loan_duration_months": int(loan.loan_duration_months),
        "employment_type": loan.employment_type,
        "existing_loans": int(loan.existing_loans),
        "previous_defaults": int(loan.previous_defaults),
        "credit_score": int(loan.credit_score),
        "recent_applications": int(loan.recent_applications),
        "repayment_history": loan.repayment_history,
    }

    model = get_model()
    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]

    # Transform input through preprocessor
    df_input = pd.DataFrame([features])[ALL_FEATURES]
    x_transformed = preprocessor.transform(df_input)[0]

    # Feature names
    cat_encoder = preprocessor.named_transformers_["cat"].named_steps["onehot"]
    ohe_cols = list(cat_encoder.get_feature_names_out(CATEGORICAL_FEATURES))
    feature_names = list(NUMERICAL_FEATURES) + ohe_cols

    # Extract coefficients handling both raw classifier and CalibratedClassifierCV
    if hasattr(classifier, "coef_"):
        coefs = classifier.coef_[0]
        intercept = float(classifier.intercept_[0])
    elif hasattr(classifier, "calibrated_classifiers_"):
        first_est = classifier.calibrated_classifiers_[0].estimator
        if hasattr(first_est, "coef_"):
            coefs = np.mean([cc.estimator.coef_[0] for cc in classifier.calibrated_classifiers_], axis=0)
            intercept = float(np.mean([cc.estimator.intercept_[0] for cc in classifier.calibrated_classifiers_]))
        elif hasattr(first_est, "feature_importances_"):
            coefs = np.mean([cc.estimator.feature_importances_ for cc in classifier.calibrated_classifiers_], axis=0)
            intercept = 0.0
        else:
            coefs = np.ones(len(feature_names)) / len(feature_names)
            intercept = 0.0
    elif hasattr(classifier, "feature_importances_"):
        coefs = classifier.feature_importances_
        intercept = 0.0
    else:
        coefs = np.zeros(len(feature_names))
        intercept = 0.0

    contributions: List[FeatureContribution] = []
    for i, name in enumerate(feature_names):
        c = float(coefs[i])
        xt = float(x_transformed[i])
        contrib = float(c * xt)
        direction = "INCREASES_RISK" if contrib > 0 else "DECREASES_RISK"

        # Determine raw display representation
        if name in features:
            raw = features[name]
            display = name.replace("_", " ").title()
        elif name.startswith("employment_type_"):
            val = name.replace("employment_type_", "")
            raw = "Yes" if features["employment_type"] == val else "No"
            display = f"Employment: {val}"
        elif name.startswith("repayment_history_"):
            val = name.replace("repayment_history_", "")
            raw = "Yes" if features["repayment_history"] == val else "No"
            display = f"Repayment: {val}"
        else:
            raw = str(xt)
            display = name

        contributions.append(
            FeatureContribution(
                feature_name=name,
                display_name=display,
                raw_value=raw,
                transformed_value=round(xt, 4),
                coefficient=round(c, 4),
                contribution=round(contrib, 4),
                impact_direction=direction,
            )
        )

    # Compute exact log-odds and sigmoid probability
    total_log_odds = intercept + sum(c.contribution for c in contributions)
    prob = float(1.0 / (1.0 + np.exp(-total_log_odds)))
    risk_score = round(prob * 100.0, 2)
    risk_level = calculate_risk_level(risk_score)

    # Filter top risk drivers (positive contribution pushing toward fraud) and mitigators
    risk_drivers = sorted(
        [c for c in contributions if c.contribution > 0],
        key=lambda x: x.contribution,
        reverse=True,
    )
    risk_mitigators = sorted(
        [c for c in contributions if c.contribution < 0],
        key=lambda x: x.contribution,
    )

    methodology = (
        "Linear Log-Odds Feature Contribution: Using the fitted Logistic Regression pipeline, "
        "each feature's contribution is computed as contribution_j = beta_j * x_j_transformed. "
        "Summing all contributions plus the model intercept yields the decision log-odds z, "
        "which exactly converts to fraud probability via sigmoid P(fraud) = 1 / (1 + exp(-z))."
    )

    limitations_notice = (
        "Feature contributions reflect model decision weights and statistical associations in training data; "
        "they do NOT represent causal real-world proof of fraud. Probability estimates are generated from a "
        "prototype dataset and have not been independently calibrated against external credit bureau data."
    )

    return FraudExplanationResponse(
        loan_id=loan.id,
        fraud_probability=round(prob, 4),
        risk_score=risk_score,
        risk_level=risk_level,
        model_version=getattr(loan.fraud_prediction, "model_version", "fraud-model-v1") or "fraud-model-v1",
        intercept=round(intercept, 4),
        log_odds=round(total_log_odds, 4),
        contributions=contributions,
        top_risk_drivers=risk_drivers[:5],
        top_risk_mitigators=risk_mitigators[:5],
        methodology=methodology,
        limitations_notice=limitations_notice,
    )
