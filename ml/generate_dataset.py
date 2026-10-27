"""
Synthetic Microfinance Loan Fraud Dataset Generator
===================================================
Generates a realistic synthetic dataset of microfinance loan applications
with multi-factor latent risk scores and Bernoulli sampling to prevent
deterministic data leakage.

Academic Notice:
The dataset is synthetic and created for prototype development. It demonstrates
technical feasibility and must not be interpreted as real-world financial data.
"""

import os
import numpy as np
import pandas as pd

RANDOM_SEED = 42
DEFAULT_SAMPLE_SIZE = 7500
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "data")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "microfinance_fraud_dataset.csv")

def generate_dataset(n_samples: int = DEFAULT_SAMPLE_SIZE, random_seed: int = RANDOM_SEED) -> pd.DataFrame:
    """
    Generates synthetic microfinance loan application records.
    Features:
      - age (int, 18-70)
      - monthly_income (float, > 0)
      - loan_amount (float, > 0)
      - loan_duration_months (int: 3, 6, 12, 18, 24, 36)
      - employment_type (categorical: Salaried, Self-Employed, Daily Wage, Informal/Gig, Unemployed)
      - existing_loans (int, >= 0)
      - previous_defaults (int, >= 0)
      - credit_score (int, 300-850)
      - recent_applications (int, >= 0)
      - repayment_history (categorical: Excellent, Good, Fair, Poor, Critical)
      - fraud_label (int: 0 = Normal, 1 = Suspicious / High Fraud Risk)
    """
    rng = np.random.default_rng(random_seed)

    # 1. Employment Type
    emp_categories = ["Salaried", "Self-Employed", "Daily Wage", "Informal/Gig", "Unemployed"]
    emp_weights = [0.32, 0.36, 0.17, 0.11, 0.04]
    employment_type = rng.choice(emp_categories, size=n_samples, p=emp_weights)

    # 2. Age (truncated normal, mostly 22-55, range 18-70)
    age_raw = rng.normal(loc=35, scale=11, size=n_samples)
    age = np.clip(np.round(age_raw), 18, 70).astype(int)

    # 3. Monthly Income (in INR, calibrated by employment type)
    # Range roughly ₹4,000 to ₹80,000
    monthly_income = np.zeros(n_samples, dtype=float)
    for i in range(n_samples):
        emp = employment_type[i]
        if emp == "Salaried":
            val = rng.lognormal(mean=10.25, sigma=0.40)  # median ~₹28,000
        elif emp == "Self-Employed":
            val = rng.lognormal(mean=10.00, sigma=0.48)  # median ~₹22,000
        elif emp == "Daily Wage":
            val = rng.lognormal(mean=9.15, sigma=0.30)   # median ~₹9,500
        elif emp == "Informal/Gig":
            val = rng.lognormal(mean=9.40, sigma=0.35)   # median ~₹12,000
        else:  # Unemployed / Occasional
            val = rng.lognormal(mean=8.50, sigma=0.25)   # median ~₹5,000
        monthly_income[i] = np.clip(round(val, 2), 4000.0, 80000.0)

    # 4. Loan Duration Months (standard microfinance tenures)
    tenure_choices = np.array([3, 6, 12, 18, 24, 36])
    tenure_probs = np.array([0.10, 0.28, 0.35, 0.12, 0.10, 0.05])
    loan_duration_months = rng.choice(tenure_choices, size=n_samples, p=tenure_probs)

    # 5. Existing Loans Count (Poisson distribution, 0 to 6)
    existing_loans_raw = rng.poisson(lam=1.1, size=n_samples)
    existing_loans = np.clip(existing_loans_raw, 0, 6).astype(int)

    # 6. Previous Defaults (geometric/zero-inflated, mostly 0, few with 1, 2, 3+)
    defaults_prob = [0.78, 0.14, 0.05, 0.02, 0.01]
    previous_defaults = rng.choice([0, 1, 2, 3, 4], size=n_samples, p=defaults_prob).astype(int)

    # 7. Repayment History (conditioned on previous defaults)
    repay_cats = ["Excellent", "Good", "Fair", "Poor", "Critical"]
    repayment_history = []
    for defs in previous_defaults:
        if defs == 0:
            probs = [0.48, 0.38, 0.11, 0.03, 0.00]
        elif defs == 1:
            probs = [0.05, 0.20, 0.45, 0.25, 0.05]
        elif defs == 2:
            probs = [0.00, 0.05, 0.25, 0.45, 0.25]
        else:
            probs = [0.00, 0.00, 0.10, 0.35, 0.55]
        repayment_history.append(rng.choice(repay_cats, p=probs))
    repayment_history = np.array(repayment_history)

    # 8. Credit Score (300 - 850, correlated with defaults and repayment history)
    repay_score_mod = {
        "Excellent": 55,
        "Good": 20,
        "Fair": -25,
        "Poor": -80,
        "Critical": -140
    }
    credit_score = np.zeros(n_samples, dtype=int)
    for i in range(n_samples):
        base_score = 660.0
        base_score += repay_score_mod[repayment_history[i]]
        base_score -= previous_defaults[i] * 55.0
        base_score -= existing_loans[i] * 12.0
        base_score += rng.normal(0, 22.0)
        credit_score[i] = int(np.clip(round(base_score), 300, 850))

    # 9. Recent Loan Applications (Inquiries in past 90 days)
    # Majority have 0-2 inquiries. Suspicious burst velocity: 4-8.
    recent_apps_raw = rng.poisson(lam=0.9, size=n_samples)
    # Inject burst application spikes in ~8% of records
    burst_mask = rng.random(n_samples) < 0.08
    recent_apps_raw[burst_mask] += rng.integers(3, 7, size=np.sum(burst_mask))
    recent_applications = np.clip(recent_apps_raw, 0, 8).astype(int)

    # 10. Loan Amount (in INR, correlated with income, duration, with intentional mismatches)
    # Range roughly ₹5,000 to ₹2,00,000
    loan_amount = np.zeros(n_samples, dtype=float)
    # Anomaly flag for loan-to-income mismatch
    mismatch_mask = rng.random(n_samples) < 0.09
    for i in range(n_samples):
        income = monthly_income[i]
        duration = loan_duration_months[i]
        if mismatch_mask[i]:
            # Severe loan-to-income mismatch: requesting 8x to 14x monthly income
            multiplier = rng.uniform(7.5, 14.0)
        else:
            # Normal microfinance ratio: requesting 0.8x to 3.5x monthly income
            multiplier = rng.uniform(0.6, 3.2)
        amount = income * multiplier * (0.85 + 0.15 * (duration / 12.0))
        loan_amount[i] = round(float(np.clip(amount, 5000.0, 200000.0)), 2)

    # -------------------------------------------------------------
    # 11. Latent Fraud-Risk Factor Modeling & Bernoulli Label Sampling
    # -------------------------------------------------------------
    # Avoids deterministic data leakage. Computes continuous risk index
    # and samples fraud_label ~ Bernoulli(P_fraud).

    repay_risk_map = {
        "Excellent": -1.2,
        "Good": -0.5,
        "Fair": 0.3,
        "Poor": 1.2,
        "Critical": 2.2
    }
    emp_risk_map = {
        "Salaried": -0.4,
        "Self-Employed": 0.0,
        "Daily Wage": 0.2,
        "Informal/Gig": 0.4,
        "Unemployed": 1.1
    }

    loan_to_income = loan_amount / monthly_income
    debt_burden_ratio = (existing_loans * 1500.0 + (loan_amount / loan_duration_months)) / monthly_income
    credit_risk_std = (650.0 - credit_score) / 100.0
    velocity_risk = (recent_applications - 1.0) / 1.5

    repay_risk = np.array([repay_risk_map[r] for r in repayment_history])
    emp_risk = np.array([emp_risk_map[e] for e in employment_type])

    # Latent continuous log-odds Z
    # Base intercept tuned to yield ~18-22% overall fraud incidence
    intercept = -2.75
    z = (
        intercept
        + 0.28 * np.clip(loan_to_income, 0, 15)
        + 0.38 * np.clip(debt_burden_ratio, 0, 10)
        + 0.52 * velocity_risk
        + 0.65 * previous_defaults
        + 0.50 * repay_risk
        + 0.42 * credit_risk_std
        + 0.25 * emp_risk
        + rng.normal(loc=0.0, scale=0.85, size=n_samples)  # Controlled stochastic noise
    )

    # Sigmoid to obtain continuous fraud probability
    p_fraud = 1.0 / (1.0 + np.exp(-z))
    # Clip probabilities to realistic bounds
    p_fraud = np.clip(p_fraud, 0.01, 0.99)

    # Sample binary fraud label from Bernoulli distribution
    fraud_label = (rng.random(n_samples) < p_fraud).astype(int)

    df = pd.DataFrame({
        "age": age,
        "monthly_income": monthly_income,
        "loan_amount": loan_amount,
        "loan_duration_months": loan_duration_months,
        "employment_type": employment_type,
        "existing_loans": existing_loans,
        "previous_defaults": previous_defaults,
        "credit_score": credit_score,
        "recent_applications": recent_applications,
        "repayment_history": repayment_history,
        "fraud_label": fraud_label,
    })

    return df

def validate_dataset(df: pd.DataFrame) -> dict:
    """
    Performs comprehensive data validation on the generated dataset.
    """
    n_rows, n_cols = df.shape
    missing_count = int(df.isnull().sum().sum())
    duplicate_count = int(df.duplicated().sum())

    total_records = len(df)
    fraud_count = int(df["fraud_label"].sum())
    normal_count = total_records - fraud_count
    fraud_percentage = round((fraud_count / total_records) * 100, 2)

    # Range checks
    ranges = {
        "age": (int(df["age"].min()), int(df["age"].max())),
        "monthly_income": (float(df["monthly_income"].min()), float(df["monthly_income"].max())),
        "loan_amount": (float(df["loan_amount"].min()), float(df["loan_amount"].max())),
        "loan_duration_months": sorted(list(df["loan_duration_months"].unique())),
        "existing_loans": (int(df["existing_loans"].min()), int(df["existing_loans"].max())),
        "previous_defaults": (int(df["previous_defaults"].min()), int(df["previous_defaults"].max())),
        "credit_score": (int(df["credit_score"].min()), int(df["credit_score"].max())),
        "recent_applications": (int(df["recent_applications"].min()), int(df["recent_applications"].max())),
    }

    # Data types
    dtypes = {col: str(dtype) for col, dtype in df.dtypes.items()}

    # Categorical distributions
    cat_dists = {
        "employment_type": df["employment_type"].value_counts().to_dict(),
        "repayment_history": df["repayment_history"].value_counts().to_dict(),
    }

    # Numerical statistics
    num_stats = df.describe().to_dict()

    return {
        "total_records": total_records,
        "total_columns": n_cols,
        "columns": list(df.columns),
        "missing_values": missing_count,
        "duplicate_rows": duplicate_count,
        "normal_count": normal_count,
        "fraud_count": fraud_count,
        "fraud_percentage": fraud_percentage,
        "ranges": ranges,
        "dtypes": dtypes,
        "categorical_distributions": cat_dists,
        "numerical_stats": num_stats,
    }

def print_validation_report(report: dict, df: pd.DataFrame):
    """
    Prints human-readable validation summary.
    """
    print("\n========================================================")
    print("      SYNTHETIC DATASET GENERATION & VALIDATION REPORT   ")
    print("========================================================")
    print(f"Total records               : {report['total_records']}")
    print(f"Total columns               : {report['total_cols']}")
    print(f"Missing values              : {report['missing_values']}")
    print(f"Duplicate rows              : {report['duplicate_rows']}")
    print("--------------------------------------------------------")
    print("CLASS DISTRIBUTION:")
    print(f"  Normal (0)                : {report['normal_count']} ({100 - report['fraud_percentage']:.2f}%)")
    print(f"  Suspicious/Fraud Risk (1) : {report['fraud_count']} ({report['fraud_percentage']}%)")
    print("--------------------------------------------------------")
    print("FEATURE RANGES & FEASIBILITY:")
    for col, r in report["ranges"].items():
        print(f"  {col:<24}: {r}")
    print("--------------------------------------------------------")
    print("CATEGORICAL DISTRIBUTIONS:")
    for cat, dist in report["categorical_distributions"].items():
        print(f"  {cat}:")
        for k, v in dist.items():
            print(f"    - {k:<15}: {v} ({v / report['total_records'] * 100:.1f}%)")
    print("--------------------------------------------------------")
    print("CORRELATION WITH FRAUD LABEL:")
    numeric_df = df.select_dtypes(include=[np.number])
    corr = numeric_df.corr()["fraud_label"].sort_values(ascending=False)
    for col, val in corr.items():
        if col != "fraud_label":
            print(f"  {col:<24}: {val:+.4f}")
    print("========================================================\n")

def save_dataset(df: pd.DataFrame, filepath: str = OUTPUT_FILE):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    df.to_csv(filepath, index=False)
    print(f"Dataset successfully saved to: {filepath}")

if __name__ == "__main__":
    print(f"Generating synthetic dataset with seed {RANDOM_SEED}...")
    dataset = generate_dataset(n_samples=DEFAULT_SAMPLE_SIZE, random_seed=RANDOM_SEED)
    rep = validate_dataset(dataset)
    rep["total_cols"] = rep["total_columns"]
    print_validation_report(rep, dataset)
    save_dataset(dataset, OUTPUT_FILE)
