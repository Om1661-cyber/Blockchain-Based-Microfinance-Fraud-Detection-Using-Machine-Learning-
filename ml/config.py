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
METADATA_FILE = os.path.join(MODELS_DIR, "model_metadata.json")

# Visual results
CONFUSION_MATRIX_FILE = os.path.join(RESULTS_DIR, "confusion_matrix.png")
ROC_CURVE_FILE = os.path.join(RESULTS_DIR, "roc_curve.png")
FEATURE_IMPORTANCE_FILE = os.path.join(RESULTS_DIR, "feature_importance.png")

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

ALL_FEATURES = NUMERICAL_FEATURES + CATEGORICAL_FEATURES
TARGET_COLUMN = "fraud_label"

# Train/Test Configuration
RANDOM_STATE = 42
TEST_SIZE = 0.20
STRATIFY = True

# Prototype Risk Thresholds (configurable)
# Note: These thresholds represent prototype decision boundaries for academic demonstration.
RISK_THRESHOLD_LOW = 30
RISK_THRESHOLD_HIGH = 70

MODEL_VERSION = "fraud-model-v1"
