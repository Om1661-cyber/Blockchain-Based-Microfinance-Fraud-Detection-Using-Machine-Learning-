import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from typing import List, Tuple
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.config import CATEGORICAL_FEATURES, NUMERICAL_FEATURES, ALL_FEATURES



def build_preprocessor(
    numerical_cols: List[str] = None,
    categorical_cols: List[str] = None,
) -> ColumnTransformer:
    """
    Constructs a ColumnTransformer that:
    1. Imputes numerical features with median and applies StandardScaler.
    2. Imputes categorical features with most_frequent and applies OneHotEncoder.
    """
    if numerical_cols is None:
        numerical_cols = NUMERICAL_FEATURES
    if categorical_cols is None:
        categorical_cols = CATEGORICAL_FEATURES

    # Numerical pipeline: Median imputation + Standard scaling
    num_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )

    # Categorical pipeline: Most-frequent imputation + One-hot encoding
    cat_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            (
                "onehot",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            ),
        ]
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", num_pipeline, numerical_cols),
            ("cat", cat_pipeline, categorical_cols),
        ],
        remainder="drop",
    )

    return preprocessor


def validate_input_dataframe(df: pd.DataFrame, expected_features: List[str] = None) -> None:
    """
    Validates that all required features exist in the input dataframe.
    Raises ValueError if required features are missing.
    """
    if expected_features is None:
        expected_features = ALL_FEATURES

    missing = [f for f in expected_features if f not in df.columns]
    if missing:
        raise ValueError(f"Input data is missing required feature(s): {missing}")


def get_transformed_feature_names(
    preprocessor: ColumnTransformer,
    numerical_cols: List[str] = None,
    categorical_cols: List[str] = None,
) -> List[str]:
    """
    Retrieves human-readable feature names after OneHotEncoding for model explainability.
    """
    if numerical_cols is None:
        numerical_cols = NUMERICAL_FEATURES
    if categorical_cols is None:
        categorical_cols = CATEGORICAL_FEATURES

    feature_names = list(numerical_cols)

    # Retrieve one-hot categories from the fitted categorical encoder
    try:
        cat_encoder = preprocessor.named_transformers_["cat"].named_steps["onehot"]
        ohe_cols = cat_encoder.get_feature_names_out(categorical_cols)
        feature_names.extend(list(ohe_cols))
    except Exception:
        # Fallback if preprocessor is not yet fitted
        feature_names.extend(categorical_cols)

    return feature_names
