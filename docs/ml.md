# Machine Learning Pipeline, Governance & Risk Calibration

## 1. Problem Statement & Architecture
Microfinance institutions disburse collateral-free, micro-credit loans to underserved borrowers. Traditional credit histories are often absent or incomplete, introducing vulnerability to multi-lender syndicates, burst application velocity, and intentional default rings.

To provide production-realistic risk management, this platform decouples **Credit Default Risk** from **Behavioral Anomaly Detection**, combines them into a calibrated composite risk score, and optimizes triage boundaries using an asymmetric financial cost matrix.

```
+---------------------------------------------------------------------------------------+
|                                APPLICATION FEATURES                                   |
| (Income, Loan Amount, Duration, Existing Debt, Velocity, Defaults, Repayment History) |
+---------------------------------------------------------------------------------------+
                                           |
                    +----------------------+----------------------+
                    |                                             |
                    v                                             v
+--------------------------------------+      +-----------------------------------------+
|     Stage 1: Credit Default Risk     |      |   Stage 2: Behavioral Anomaly Detection |
|  - Calibrated Classifier (CV=5)      |      |  - Unsupervised Isolation Forest        |
|  - Probability of Default (0.0–1.0)  |      |  - Debt burden & velocity stress        |
|  - Calibrated Score: 0.0–100.0       |      |  - Anomaly Score: 0.0–100.0             |
+--------------------------------------+      +-----------------------------------------+
                    |                                             |
                    +----------------------+----------------------+
                                           |
                                           v
             +------------------------------------------------------------+
             |                 COMPOSITE RISK TIER ENGINE                 |
             | Score = (0.65 * CreditRiskScore) + (0.35 * AnomalyScore)   |
             | Plus Deterministic Rule Flags (HIGH flags force review)    |
             +------------------------------------------------------------+
                                           |
                                           v
             +------------------------------------------------------------+
             |            COST-MATRIX OPTIMIZED DECISION BOUNDARIES       |
             | - LOW    (Score < 20) : Automated Approval (Green Channel)|
             | - MEDIUM (20 <= Score < 60) : Officer Manual Review       |
             | - HIGH   (Score >= 60): Fraud Review / Immediate Rejection|
             +------------------------------------------------------------+
```

---

## 2. Dataset Overview
- **Location**: `ml/data/microfinance_fraud_dataset.csv`
- **Total Records**: 7,500
- **Total Features**: 10 input variables + 1 target variable (`fraud_label`)
- **Missing Values**: 0
- **Duplicates**: 0
- **Class Distribution**:
  - `Normal (0)`: 5,828 records (77.71%)
  - `Fraud-Risk / Suspicious (1)`: 1,672 records (22.29%)
- **Currency Calibration**: All financial variables are calibrated to realistic Indian Rupee (INR ₹) scales:
  - Monthly Income: ₹4,000 to ₹80,000 (stratified by employment type)
  - Loan Amounts: ₹5,000 to ₹2,00,000

---

## 3. Important Academic & Synthetic Data Notice
> **Academic & Regulatory Notice**:
> The ML model is trained and evaluated on synthetic data generated for prototype development. The results demonstrate technical feasibility, cryptographic verification, and operational governance, but must NOT be interpreted as empirical real-world fraud detection performance.
> Real-world deployment requires integration with authorized credit information companies (e.g. CRIF High Mark, Equifax, CIBIL) and historical bureau default portfolios.

---

## 4. Probability Calibration (CalibratedClassifierCV)
Raw machine learning classifiers (such as tree ensembles or regularized logistic regression) often produce distorted posterior probabilities near decision boundaries.
- **Methodology**: 5-fold cross-validation with Platt sigmoid scaling: `CalibratedClassifierCV(estimator=base_estimator, method="sigmoid", cv=5)`.
- **Validation**: Evaluated using the **Brier Score Loss**:
  $$\text{Brier} = \frac{1}{N} \sum_{i=1}^N (p_i - y_i)^2$$
- **Empirical Brier Score**: `0.1316` (Low error demonstrating accurate probability mapping).
- **Reliability Diagram**: Saved to `ml/results/calibration_curve.png`.

---

## 5. Behavioral Anomaly Detection (Isolation Forest)
In microfinance, an applicant may have an acceptable credit score but exhibit suspicious multi-borrowing behavior or velocity bursts.
- **Engine**: Unsupervised `IsolationForest` (`ml/models/anomaly_model.pkl`).
- **Features Analyzed**:
  - `loan_to_income`: Loan amount relative to monthly earnings.
  - `recent_applications`: Velocity inquiries in the preceding 90 days.
  - `existing_loans`: Current active loan burden across lenders.
  - `loan_amount` and `loan_duration_months`.
- **Normalization**: Monotonically scales raw isolation tree path lengths into an intuitive 0.0–100.0 anomaly score. Scores $\ge 50.0$ indicate severe deviations from borrowing norms.

---

## 6. Cost Matrix Threshold Optimization
In fraud detection, fixed arbitrary thresholds (e.g., 30/70) cause severe financial losses because the cost of an undetected fraudulent loan (loss of principal) is dramatically higher than the cost of manual investigation friction.

### Cost Configuration (`ml/config.py`):
- **Cost of False Negative ($C_{\text{FN}}$)**: **₹25,000.00** (Undetected loan default write-off)
- **Cost of False Positive ($C_{\text{FP}}$)**: **₹1,500.00** (Operational friction & officer review)
- **Cost of True Positive ($C_{\text{TP}}$)**: **₹300.00** (Preventative verification cost)
- **Cost of True Negative ($C_{\text{TN}}$)**: **₹0.00** (Automated instant processing)

### Expected Cost Optimization Function:
$$\text{Cost}(t) = \text{FN}(t) \cdot C_{\text{FN}} + \text{FP}(t) \cdot C_{\text{FP}} + \text{TP}(t) \cdot C_{\text{TP}} + \text{TN}(t) \cdot C_{\text{TN}}$$

### Optimization Results:
- **Optimal Probability Cutoff**: `0.0500` (minimizes total institution loss)
- **Calibrated Low Boundary**: `20 / 100` (Eligible for green-channel automated approval)
- **Calibrated High Boundary**: `60 / 100` (Mandatory fraud review / rejection)
- Thresholds are persisted in `model_metadata.json` and dynamically read by `backend/app/core/config.py`.

---

## 7. Algorithmic Fairness & Demographic Parity Audit
To comply with fair lending standards (Equal Credit Opportunity Act / ECOA Reg B and RBI fair lending directives), `ml/fairness.py` continuously audits decisions across protected demographic slices.

### Evaluated Cohorts:
1. **Age Cohorts**: `<25` (Young Adults), `25-45` (Prime Working), `>45` (Senior / Mature)
2. **Employment Types**: `Salaried`, `Self-Employed`, `Daily Wage`, `Informal / Agriculture`, `Unemployed`

### Four-Fifths (80%) Disparate Impact Standard:
$$\text{Disparate Impact Ratio} = \frac{\min(\text{Approval Rate})}{\max(\text{Approval Rate})} \ge 0.80$$

### Audit Findings (`ml/results/fairness_report.json`):
- **Age Disparate Impact Ratio**: `0.9694` (Status: **PASS**, no adverse youth discrimination)
- **Employment Disparate Impact Ratio**: `0.9524` (Status: **PASS**, fair inclusion across informal sectors)
- **Overall Adverse Impact Flag**: `False`

---

## 8. Distribution Drift Monitoring (PSI & KS Test)
`ml/monitor.py` provides production monitoring against non-stationary populations:
- **Population Stability Index (PSI)**:
  $$\text{PSI} = \sum \left( \% \text{Actual} - \% \text{Baseline} \right) \times \ln\left( \frac{\% \text{Actual}}{\% \text{Baseline}} \right)$$
  - $\text{PSI} < 0.10$: Stable / negligible drift
  - $0.10 \le \text{PSI} < 0.25$: Moderate drift (Warning)
  - $\text{PSI} \ge 0.25$: Critical drift (Retraining required)
- **Kolmogorov-Smirnov (KS) Test**: 2-sample cumulative distribution divergence check.
- **Audit Findings**: Overall status **HEALTHY** with zero moderate or critical drift features.

---

## 9. External Shifted-Distribution Validation
To evaluate robustness under economic stress, `ml/evaluate.py` benchmarks the calibrated model against a held-out dataset ($N=2,500$, seed=999) with 20% lower incomes, 25% larger loan requests, and higher baseline default tendencies.

### Held-Out Validation Results (`ml/results/external_validation_report.json`):
- **ROC-AUC**: `0.8553`
- **Precision**: `0.8289`
- **Recall**: `0.3617`
- **F1-Score**: `0.5036`
- **Brier Score**: `0.1596`
The model maintains strong discriminative ability under domain shift, confirming robustness against macro-economic cycles.

---

## 10. Cryptographic Model Governance
Every model artifact and training dataset is hashed using SHA-256 and registered:
- **Model Version**: `fraud-model-v2`
- **Model File SHA-256**: `b4c6fe935f40677ac9d611e505c1deaa21f8c99eb02e1c397ac2194893d7dccf`
- **Training Dataset SHA-256**: `42c18b271628efb6f8bd0a2ac425c4555d0cb7058a62b5b5cabd5376e75177ee`
- **Anomaly Model SHA-256**: `d8023f1e7ec89c92fa48f11221918d232413d5d3ff42e8d491623edb628c0223`

The `model_hash` is recorded on every PostgreSQL `fraud_predictions` row and forms an integral component of the canonical hash anchored to the blockchain in Phase 5.
