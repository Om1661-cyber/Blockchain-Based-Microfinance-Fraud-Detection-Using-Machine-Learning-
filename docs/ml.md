# Machine Learning Pipeline & Model Evaluation

## 1. Problem Statement
Microfinance institutions disburse small, collateral-free loans to underserved individuals and micro-entrepreneurs. Because conventional formal credit histories are often sparse, microfinance lenders face risks from fraudulent multi-borrowing, inflated income declarations, burst inquiry velocities, and intentional default syndicates. 

This ML service analyzes borrower demographic and loan request features to predict a **fraud-risk probability**, compute a **0–100 risk score**, and assign a **risk classification** (`LOW`, `MEDIUM`, `HIGH`) to support automated triage and manual review.

---

## 2. Dataset Overview
- **Location**: `ml/data/microfinance_fraud_dataset.csv`
- **Total Records**: 7,500
- **Total Features**: 10 input variables + 1 target variable (`fraud_label`)
- **Missing Values**: 0
- **Duplicates**: 0
- **Class Distribution**:
  - `Normal (0)`: 5,606 records (74.75%)
  - `Fraud-Risk / Suspicious (1)`: 1,894 records (25.25%)
- **Imbalance Handling**: The dataset preserves an intentional ~25% positive prevalence. To avoid distorting evaluation, test data is never artificially balanced or resampled; models utilize class-weighted loss penalties during training.

---

## 3. Important Academic & Prototype Notice
> **Academic Disclaimer**:
> The ML model is trained and evaluated on synthetic data generated for prototype development. The results demonstrate technical feasibility and must not be interpreted as real-world fraud-detection performance.
> A high fraud risk prediction indicates that an application matches suspicious risk patterns; it does NOT constitute definitive legal proof of fraud.

---

## 4. Input Features

### Numerical Features (8)
1. `age` (18–70): Borrower age.
2. `monthly_income` (₹4,000.00–₹80,000.00): Borrower monthly income in INR.
3. `loan_amount` (₹5,000.00–₹2,00,000.00): Requested loan principal in INR.
4. `loan_duration_months` (3, 6, 12, 18, 24, 36): Loan tenure.
5. `existing_loans` (0–6): Active loans across microfinance lenders.
6. `previous_defaults` (0–4): Historical count of loan defaults.
7. `credit_score` (300–783): Calibrated credit rating score.
8. `recent_applications` (0–8): Inquiries in the preceding 90 days.

### Categorical Features (2)
9. `employment_type`: `Salaried`, `Self-Employed`, `Daily Wage`, `Informal/Gig`, `Unemployed`.
10. `repayment_history`: `Excellent`, `Good`, `Fair`, `Poor`, `Critical`.

### Target Column
- `fraud_label`: Binary label (0 = Normal, 1 = Suspicious / High Fraud Risk).

---

## 5. Synthetic Fraud Scenarios Simulated
To prevent deterministic data leakage, target labels were not assigned by any single threshold:
1. **Application Velocity Spikes**: Multiple recent inquiries submitted across short intervals.
2. **Excessive Debt Burden**: High ratio of existing debt servicing to income.
3. **Previous Default Patterns**: Prior default history combined with reduced credit scores.
4. **Loan-to-Income Mismatch**: Unusually large loan amounts relative to reported monthly income.
5. **Deteriorating Repayment Pattern**: History of late or missed installments.
6. **Compound Suspicious Behavior**: Multiple concurrent borderline risk signals.

Labels were sampled probabilistically via Bernoulli trial over continuous latent log-odds $Z$ with added Gaussian noise $\epsilon \sim \mathcal{N}(0, 0.85^2)$ to produce realistic class overlap and non-trivial boundaries.

---

## 6. Preprocessing Architecture
Preprocessing uses a Scikit-learn `ColumnTransformer` embedded directly inside a pipeline:
- **Numerical Pipeline**:
  - `SimpleImputer(strategy="median")`
  - `StandardScaler()`
- **Categorical Pipeline**:
  - `SimpleImputer(strategy="most_frequent")`
  - `OneHotEncoder(handle_unknown="ignore", sparse_output=False)`
- **Data Leakage Safeguard**:
  The preprocessor is **strictly fit only on the 80% training set** and never on the held-out test set. The fitted preprocessor is saved as part of the unified pipeline artifact (`fraud_model.pkl`), guaranteeing that training and runtime inference use identical scaling and encodings.

---

## 7. Train / Test Split
- **Split Ratio**: 80% Training (6,000 samples), 20% Testing (1,500 samples)
- **Stratification**: Stratified by `fraud_label` (Train fraud rate: 25.25%; Test fraud rate: 25.27%)
- **Reproducibility**: Fixed random seed (`random_state=42`)

---

## 8. Models Trained & Evaluated

### Model 1: Logistic Regression Baseline
- Architecture: `StandardScaler` + `OneHotEncoder` + `LogisticRegression(max_iter=1000, class_weight='balanced', random_state=42)`
- Evaluated on test set ($N=1,500$).

### Model 2: Random Forest Classifier
- Architecture: `StandardScaler` + `OneHotEncoder` + `RandomForestClassifier(n_estimators=100, max_depth=12, min_samples_split=5, min_samples_leaf=2, class_weight='balanced_subsample', random_state=42)`
- Evaluated on test set ($N=1,500$).

---

## 9. Evaluation Metrics & Measured Results

### Performance Comparison Table (Test Set $N=1,500$)
| Model | Accuracy | Precision | Recall | F1-Score | ROC-AUC |
|---|---|---|---|---|---|
| **Logistic Regression** | 0.7687 | 0.5315 | **0.7124** | **0.6088** | **0.8166** |
| **Random Forest** | **0.8053** | **0.6218** | 0.5858 | 0.6033 | 0.8125 |

### Confusion Matrices ($N=1,500$)
- **Logistic Regression**:
  - True Negative (TN): 883 | False Positive (FP): 238
  - False Negative (FN): 109 | True Positive (TP): 270
- **Random Forest**:
  - True Negative (TN): 986 | False Positive (FP): 135
  - False Negative (FN): 157 | True Positive (TP): 222

### Metric Tradeoffs in Fraud Detection
- **Recall (Sensitivity)**: Measures the proportion of actual suspicious applications detected. Higher recall lowers False Negatives ($FN$). In microfinance fraud detection, missed fraud ($FN$) creates severe financial default losses.
- **Precision**: Measures the proportion of flagged applications that are genuinely suspicious. Higher precision lowers False Positives ($FP$), minimizing administrative manual review load.
- **ROC-AUC**: Measures the model's ability to rank high-risk applications above normal applications across all classification thresholds.

---

## 10. Model Selection Rationale
**Selected Final Model**: **Logistic Regression** (`fraud_model.pkl`)

### Why Logistic Regression Was Selected:
1. **Superior Recall on Fraud Cases**: Logistic Regression detected **71.24%** of suspicious applications (270 caught, only 109 missed), compared to Random Forest's **58.58%** (222 caught, 157 missed). Missing 48 additional fraudulent loans in Random Forest represents significant unmitigated credit risk.
2. **Higher Discriminative Power**: Logistic Regression achieved a higher ROC-AUC score (**0.8166** vs **0.8125**).
4. **Continuous Risk Scoring Suitability**: Logistic Regression produces continuous probability estimates that are suitable for converting to a prototype risk score (0–100). Probability calibration has not been independently validated in this prototype.

---

## 11. Feature Importance (Random Forest Analysis)

Extracting Gini impurity reduction from the Random Forest model reveals which features were most influential:

| Rank | Feature | Relative Importance |
|---|---|---|
| 1 | `credit_score` | 21.52% |
| 2 | `loan_amount` | 21.45% |
| 3 | `monthly_income` | 12.11% |
| 4 | `previous_defaults` | 9.42% |
| 5 | `recent_applications` | 7.99% |
| 6 | `age` | 7.54% |
| 7 | `loan_duration_months` | 3.84% |
| 8 | `existing_loans` | 3.28% |
| 9 | `repayment_history_Poor` | 2.36% |
| 10 | `repayment_history_Excellent` | 2.13% |

> **Explainability Disclaimer**:
> Feature importance indicates how much the model relied on a feature for its predictions. It does NOT prove that the feature causes fraud.

---

## 12. Risk Scoring & Thresholds

### Risk Score Calculation
$$\text{risk\_score} = \text{round}(\text{fraud\_probability} \times 100, 2)$$

### Classification Tiers
- **LOW** (`risk_score < 30`): Normal application; eligible for automated processing.
- **MEDIUM** (`30 <= risk_score < 70`): Borderline risk; flagged for manual credit officer review.
- **HIGH** (`risk_score >= 70`): Elevated fraud pattern; routed for senior fraud review.

---

## 13. Test Predictions on Demonstration Cases

```
Case 1: Low-Risk Borrower (Salaried, no defaults, high credit score)
  - Fraud Probability: 0.0852
  - Risk Score       : 8.52
  - Classification   : LOW

Case 2: Medium-Risk Borrower (Self-Employed, fair history, moderate debt)
  - Fraud Probability: 0.4352
  - Risk Score       : 43.52
  - Classification   : MEDIUM

Case 3: High-Risk Application (Unemployed, 3 defaults, burst inquiries, loan mismatch)
  - Fraud Probability: 0.9984
  - Risk Score       : 99.84
  - Classification   : HIGH
```

---

## 14. How to Retrain and Predict

### Retrain Pipeline
```powershell
py -3.13 ml/train.py
```
This regenerates:
- `ml/models/fraud_model.pkl` (Unified Scikit-learn Pipeline)
- `ml/models/model_metadata.json` (Versioning and metrics)
- `ml/results/confusion_matrix.png`
- `ml/results/roc_curve.png`
- `ml/results/feature_importance.png`

### Run Inference
```python
from ml.predict import predict_fraud_risk

sample = {
    "age": 35,
    "monthly_income": 600.0,
    "loan_amount": 1000.0,
    "loan_duration_months": 12,
    "employment_type": "Salaried",
    "existing_loans": 1,
    "previous_defaults": 0,
    "credit_score": 680,
    "recent_applications": 1,
    "repayment_history": "Good"
}

result = predict_fraud_risk(sample)
print(result)
# Output: {'fraud_probability': 0.1742, 'risk_score': 17.42, 'risk_level': 'LOW', 'model_version': 'fraud-model-v1'}
```
