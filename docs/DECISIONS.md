# Architectural and Implementation Decisions

This document records key technical decisions, trade-offs, and rationale adopted during the evolution of the Microfinance Fraud Detection and Blockchain Audit Platform.

---

## Phase 1: Security Defaults, Dependency Standardization & Currency Realism

### 1. Dependency Management and JWT Standardization
- **Decision:** Removed obsolete/unused `python-jose` and `passlib` packages. Standardized on `PyJWT` (already used throughout `backend/app/core/security.py`) and direct `bcrypt` password hashing. Added pinned versions for `eth-account`, `py-solc-x`, `cryptography`, `pydantic`, `fastapi`, and `sqlalchemy`.
- **Rationale:** Eliminate duplicate and dormant cryptographic dependencies, simplify vulnerability surface, and align lockfile with actual codebase imports.

### 2. Currency Alignment to Indian Rupee (INR ₹)
- **Decision:** Recalibrated the ML dataset generation in `ml/generate_dataset.py` from USD to realistic INR values:
  - Monthly Income: ₹4,000 to ₹80,000, stratified by employment category (Salaried: ₹12k–₹80k, Self-Employed: ₹8k–₹75k, Daily Wage: ₹5k–₹18k, Informal/Gig: ₹6k–₹25k, Unemployed: ₹4k–₹10k).
  - Loan Amounts: ₹5,000 to ₹2,00,000.
  - Existing Loan monthly burden: scaled to INR ₹1,500/loan.
- **Rationale:** The entire user interface, borrower loan submission forms, and administrative audit logs are natively formatted in INR (₹). A USD-scaled ML model produced skewed inferences when presented with real INR loan amounts.

### 3. Production Environment Enforcement and Startup Invariants
- **Decision:** Added `ENVIRONMENT` config variable (`production` by default; `development` and `test` permitted). In `production` mode, the backend application strictly refuses to start if:
  1. `SECRET_KEY` uses insecure default placeholders or is shorter than 32 characters.
  2. `DEBUG` is set to `True`.
  3. `CORS_ORIGINS` contains the wildcard `*`.
  4. No blockchain signer (`BLOCKCHAIN_PRIVATE_KEY`) is configured.
  5. In any environment where CORS uses `*`, `allow_credentials` is strictly disabled (`False`).
- **Rationale:** Prevent accidental deployment with development defaults, preventing credential leakage via misconfigured CORS and unauthorized access to blockchain keys.

### 4. Configurable Blockchain Network Name
- **Decision:** Replaced hardcoded "Anvil Local EVM" strings across backend services, API responses, and frontend displays with `BLOCKCHAIN_NETWORK_NAME` from configuration.
- **Rationale:** Allows seamless switching between Anvil, Sepolia testnet, Polygon Amoy, and private enterprise chains (Besu) without code changes.

### 5. Deployment Script Private Key Sanitization
- **Decision:** Updated `blockchain/deploy.py` to read the deployer private key from `BLOCKCHAIN_PRIVATE_KEY`. Anvil's default development key is only allowed if `ENVIRONMENT=development` and Chain ID is `31337`.
- **Rationale:** Prevents accidental leakage of private keys or deployment of test credentials to public networks.

---

## Phase 2: Borrower Identity (KYC), Server-Side History & Rules Engine

### 1. Server-Side Derivation of Credit History
- **Decision:** Completely stripped self-reported history inputs (`credit_score`, `previous_defaults`, `existing_loans`, `recent_applications`, `repayment_history`) from the borrower loan submission schema (`LoanApplicationCreate`) and the React UI form (`ApplyLoan.jsx`). Introduced `history_service.py` to derive these attributes server-side across all historical loan records and repayments for the authenticated borrower.
- **Rationale:** Self-reported credit scores and past defaults in fraud detection systems create massive moral hazard and render ML inference useless. Computing these directly from platform history guarantees integrity.

### 2. Borrower KYC and Identity Deduplication
- **Decision:** Implemented `borrower_profiles` table with field-level Fernet encryption for full name and phone number at rest. Created a one-way deterministic HMAC-SHA256 hash (`national_id_hmac`) with unique index to block multi-account fraud without storing raw national identifiers.
- **Rationale:** Satisfies privacy mandates (India DPDP Act / GDPR) by avoiding raw PII storage, while providing strict Sybil and multi-account identity collision prevention.

### 3. Deterministic Rule-Based Fraud Signals
- **Decision:** Created `fraud_rules.py` running five core heuristic detectors in parallel with the ML pipeline:
  - `SHARED_IDENTITY_OR_PHONE` (HIGH)
  - `APPLICATION_VELOCITY_7D` / `30D` / `90D` (HIGH / MEDIUM)
  - `LOAN_TO_INCOME_EXCESS` (>12x) (HIGH)
  - `REPEATED_HIGH_RISK_REJECTIONS` (HIGH)
  - `SUDDEN_INCOME_CHANGE` (>100% jump) (MEDIUM)
  Any triggered HIGH severity flag sets `flagged_for_manual_review = True` and forces triage status to `MANUAL_REVIEW` or `FRAUD_REVIEW`.
- **Rationale:** Combines deterministic business invariants with statistical ML inference. Statistical models alone can miss sudden shifts or extreme outliers that rules catch trivially.

### 4. Group Lending Infrastructure
- **Decision:** Added `groups` and `group_members` tables and REST endpoints supporting cooperative peer-guarantee lending circles, with optional `group_id` linkage on loan applications.
- **Rationale:** Core microfinance tenet (Joint Liability Groups / Grameen model), allowing community peer enforcement and collective credit history tracking.

