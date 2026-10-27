# Data Privacy and Compliance Architecture (DPDP Act & GDPR Alignment)

## 1. Regulatory Context & Objectives

The Microfinance Fraud Detection and Blockchain Audit Platform operates under strict data protection mandates, specifically:
1. **Digital Personal Data Protection Act, 2023 (DPDP Act, India)**
2. **General Data Protection Regulation (GDPR, EU Regulation 2016/679)**
3. **Reserve Bank of India (RBI) Regulatory Framework for Microfinance Loans**

In traditional systems, storing immutable records on a public or consortium blockchain frequently conflicts with data privacy rights—most notably the **Right to Erasure / Right to be Forgotten** (DPDP Section 12, GDPR Article 17). This document details how our architecture harmonizes immutable blockchain audit trails with zero-PII storage and right-to-erasure compliance.

---

## 2. Core Privacy Tenet: Zero PII on the Blockchain

**Absolute Rule:** Plaintext Personally Identifiable Information (PII) is **never** transmitted to, processed by, or stored on the blockchain.

### On-Chain vs. Off-Chain Data Separation

| Data Classification | Storage Medium | Protection Mechanism | Examples |
| :--- | :--- | :--- | :--- |
| **Borrower PII** | PostgreSQL | Fernet AES-128-CBC encryption at rest with server secret `PROFILE_ENCRYPTION_KEY` | Full Name, Phone Number, Email, Home Address |
| **National ID (Aadhaar / Voter ID)** | PostgreSQL & Smart Contract | One-way salted HMAC-SHA256 (`national_id_hmac`) with server secret `IDENTITY_HMAC_KEY` | `0x4a9b...` (Never the raw 12-digit number) |
| **Loan Financial State** | PostgreSQL & Smart Contract | Canonical Versioned HMAC-SHA256 (`application_hash`) | Amount, Duration, Monthly Income, Employment Type, Credit Score, Status, Model Hash |
| **Risk Scoring & Explanations** | PostgreSQL | Hashed model weights, SHAP values, rule signal flags | Probability (0.045), Tier (LOW), Model Hash (`0x7f2a...`) |

---

## 3. Mathematical Proof: Hash Validity After Anonymization

A central challenge in blockchain-backed systems is preserving cryptographic verification after personal data is deleted upon a data principal's erasure request.

### The Canonical Hash Formula (Version 2)
The canonical application digest anchored on the smart contract is computed as:
$$\text{ApplicationHash} = \text{HMAC-SHA256}_{K}(\text{CanonicalString})$$

Where $\text{CanonicalString}$ is deterministically formatted:
```text
loan_id:{id}|amount:{loan_amount:.2f}|duration:{loan_duration_months}|income:{monthly_income:.2f}|
employment:{employment_type}|existing_loans:{existing_loans}|defaults:{previous_defaults}|
credit_score:{credit_score}|recent_apps:{recent_applications}|repayment:{repayment_history}|
prob:{fraud_probability:.4f}|risk:{risk_level}|version:{model_version}|status:{status}|model_hash:{model_hash}
```

### Invariant Analysis
1. **Independence from PII:** The string contains **zero** personal identifiers (no borrower name, no phone number, no email address, no physical location).
2. **Identity Decoupling:** The borrower is referenced only by the platform-assigned integer `loan_id` and the one-way `identityHash`.
3. **Immutability of Financial Truth:** When a user exercises their Right to Erasure via `POST /api/privacy/anonymize`:
   - `User.name` is replaced with `Redacted User #{id}`.
   - `User.email` is replaced with `anonymized_{id}@redacted.local`.
   - `BorrowerProfile.full_name_encrypted` is re-encrypted with placeholder text.
   - `BorrowerProfile.phone_encrypted` is re-encrypted with dummy digits.
   - **`LoanApplication` financial features remain untouched.**
4. **Verification Result:**
   $$\text{ComputedHash}(\text{AnonymizedLoan}) = \text{AnchorHash}_{\text{Blockchain}}$$
   The smart contract verification function `verifyLoan(loanId, computedHash)` continues to evaluate to **`true`**, proving mathematically that neither the loan parameters nor historical fraud evaluations were altered, while all personal data has been completely erased.

---

## 4. Consent Lifecycle Management (`ConsentRecord`)

Under Section 6 of the DPDP Act, processing personal data requires free, informed, specific, and unconditional consent with the ability to withdraw at any time.

The platform provides dedicated consent endpoints:
- `POST /api/privacy/consent`: Records or updates explicit consent.
  - `DATA_PROCESSING`: Core underwriting and loan servicing.
  - `CREDIT_BUREAU`: Querying internal and third-party credit histories.
  - `BLOCKCHAIN_ANCHORING`: Cryptographic anchoring of application state digests.
- `GET /api/privacy/export`: Complete data portability package (JSON) providing full transparency into all data retained for the borrower.

---

## 5. Statutory Data Retention Schedule

In compliance with the **RBI Master Direction for Non-Banking Financial Companies (NBFC-MFIs)** and the **Prevention of Money Laundering Act (PMLA)**:
- Financial transaction records, underwriting logs, and loan repayment snapshots must be preserved for **7 years (2,555 days)** post-closure.
- Server configuration `DATA_RETENTION_DAYS=2555` governs automated archival policies.
- Anonymization requests redact personal identifying traits while retaining statutory accounting and audit trails.
