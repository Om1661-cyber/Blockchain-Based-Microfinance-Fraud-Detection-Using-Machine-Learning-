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
