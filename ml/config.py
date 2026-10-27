import os
import sys

# Ensure workspace root is always discoverable
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Base directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODELS_DIR = os.path.join(BASE_DIR, "models")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


# Data files
DATA_FILE = os.path.join(DATA_DIR, "microfinance_fraud_dataset.csv")
MODEL_FILE = os.path.join(MODELS_DIR, "fraud_model.pkl")
ANOMALY_MODEL_FILE = os.path.join(MODELS_DIR, "anomaly_model.pkl")
METADATA_FILE = os.path.join(MODELS_DIR, "model_metadata.json")

# Visual results & Reports
CONFUSION_MATRIX_FILE = os.path.join(RESULTS_DIR, "confusion_matrix.png")
ROC_CURVE_FILE = os.path.join(RESULTS_DIR, "roc_curve.png")
FEATURE_IMPORTANCE_FILE = os.path.join(RESULTS_DIR, "feature_importance.png")
CALIBRATION_CURVE_FILE = os.path.join(RESULTS_DIR, "calibration_curve.png")
FAIRNESS_REPORT_FILE = os.path.join(RESULTS_DIR, "fairness_report.json")
DRIFT_REPORT_FILE = os.path.join(RESULTS_DIR, "drift_report.json")
EXTERNAL_VALIDATION_FILE = os.path.join(RESULTS_DIR, "external_validation_report.json")

# Feature Definitions
NUMERICAL_FEATURES = [
    "age",
    "monthly_income",
    "loan_amount",
    "loan_duration_months",
    "existing_loans",
    "previous_defaults",
    "credit_score",
    "recent_applications",
]

CATEGORICAL_FEATURES = [
    "employment_type",
    "repayment_history",
]

# Behavioral features for unsupervised Isolation Forest anomaly detection
ANOMALY_FEATURES = [
    "monthly_income",
    "loan_amount",
    "loan_duration_months",
    "existing_loans",
    "recent_applications",
]

ALL_FEATURES = NUMERICAL_FEATURES + CATEGORICAL_FEATURES
TARGET_COLUMN = "fraud_label"

# Train/Test Configuration
RANDOM_STATE = 42
TEST_SIZE = 0.20
STRATIFY = True

# Cost Matrix Configuration (INR impact)
# Missed fraud (FN) causes loss of principal; false alert (FP) causes manual review cost
COST_FALSE_NEGATIVE = 25000.0  # Avg loss from undetected fraudulent loan
COST_FALSE_POSITIVE = 1500.0   # Operational cost of manual review & friction
COST_TRUE_POSITIVE = 300.0     # Cost of review to prevent fraud
COST_TRUE_NEGATIVE = 0.0       # Automated frictionless disbarment
MAX_REVIEW_CAPACITY_PCT = 0.25 # Maximum 25% of applications routed to manual review queue

# Fallback Risk Thresholds (updated dynamically from model_metadata.json post-training)
RISK_THRESHOLD_LOW = 30
RISK_THRESHOLD_HIGH = 70

MODEL_VERSION = "fraud-model-v2"

