# REST API Specifications

The FastAPI backend exposes interactive OpenAPI / Swagger documentation at `http://localhost:8000/docs` and ReDoc at `http://localhost:8000/redoc`.

---

## 1. Authentication (`/api/auth`)

- **`POST /api/auth/register`**
  - **Summary**: Register borrower account with bcrypt password hashing (strictly defaults to `BORROWER`).
  - **Auth**: Public.
  - **Status**: `201 Created`
- **`POST /api/auth/login`**
  - **Summary**: Authenticate email and password; returns signed PyJWT access token.
  - **Auth**: Public.
  - **Status**: `200 OK`
- **`GET /api/auth/me`**
  - **Summary**: Retrieve current authenticated profile. Never exposes password hashes.
  - **Auth**: Bearer JWT (`BORROWER` or `ADMIN`).
  - **Status**: `200 OK`
- **`GET /api/auth/admin-check`**
  - **Summary**: Role check verifying administrative privileges (returns `403 Forbidden` for borrowers).
  - **Auth**: Bearer JWT (`ADMIN`).
  - **Status**: `200 OK`

---

## 2. Loan Management (`/api/loans`)

- **`POST /api/loans/`**
  - **Summary**: Submit loan application, execute automated ML fraud risk scoring, set review status, and log audit record.
  - **Auth**: Bearer JWT (`BORROWER`).
  - **Status**: `201 Created`
- **`GET /api/loans/`**
  - **Summary**: List applications (filtered to current user for borrowers; all platform applications for admins).
  - **Auth**: Bearer JWT.
  - **Status**: `200 OK`
- **`GET /api/loans/{loan_id}`**
  - **Summary**: Retrieve detailed loan record by ID.
  - **Auth**: Loan owner (`BORROWER`) or `ADMIN`.
  - **Status**: `200 OK` / `403 Forbidden` / `404 Not Found`

---

## 3. Fraud Prediction & Explainability (`/api/fraud`)

- **`GET /api/fraud/{loan_id}`**
  - **Summary**: Retrieve fraud probability (0–1), risk score (0–100), risk tier (`LOW`, `MEDIUM`, `HIGH`), and model version.
  - **Auth**: Loan owner or `ADMIN`.
  - **Status**: `200 OK`
- **`GET /api/fraud/{loan_id}/explain`**
  - **Summary**: Retrieve transparent individual feature-level prediction explanation. Calculates per-feature log-odds contributions, model intercept, top positive risk drivers, top risk mitigators, and academic notices.
  - **Auth**: Loan owner or `ADMIN`.
  - **Status**: `200 OK`
- **`POST /api/fraud/predict/{loan_id}`**
  - **Summary**: Trigger or refresh ML inference for a loan application using the trained model pipeline.
  - **Auth**: Bearer JWT (`ADMIN`).
  - **Status**: `200 OK`

---

## 4. Blockchain & Audit Verification (`/api/blockchain`)

- **`GET /api/blockchain/status`**
  - **Summary**: Connectivity and contract deployment status for the local Anvil EVM node (`http://127.0.0.1:8545`).
  - **Auth**: Public.
  - **Status**: `200 OK`
- **`POST /api/blockchain/register/{loan_id}`**
  - **Summary**: Compute deterministic 32-byte SHA-256 canonical hash, submit signed `registerLoan` transaction to `MicrofinanceLoanRegistry` smart contract, wait for receipt, and record metadata into `blockchain_transactions`.
  - **Auth**: Bearer JWT (`ADMIN`).
  - **Status**: `201 Created` / `400 Bad Request` (already registered) / `503 Service Unavailable`
- **`GET /api/blockchain/{loan_id}`**
  - **Summary**: Retrieve on-chain transaction hash, contract address, block timestamp, and recorded hash.
  - **Auth**: Loan owner or `ADMIN`.
  - **Status**: `200 OK`
- **`GET /api/blockchain/verify/{loan_id}`**
  - **Summary**: Recompute off-chain SHA-256 hash from PostgreSQL and cryptographically verify against the immutable hash anchored on the smart contract. Returns `verified=true` on exact match, or `verified=false` with tamper detection alert on mismatch.
  - **Auth**: Loan owner or `ADMIN`.
  - **Status**: `200 OK`

---

## 5. Administrative Controls (`/api/admin`)

- **`GET /api/admin/metrics`**
  - **Summary**: Retrieve real aggregated PostgreSQL statistics: total applications, status breakdown (`PENDING`, `MANUAL_REVIEW`, `FRAUD_REVIEW`, `APPROVED_FOR_PROCESSING`, `APPROVED`, `REJECTED`), ML risk classification distribution (`LOW`, `MEDIUM`, `HIGH`), and number of blockchain-anchored applications.
  - **Auth**: Bearer JWT (`ADMIN`).
  - **Status**: `200 OK`
- **`PATCH /api/admin/loans/{loan_id}/decision`**
  - **Summary**: Make administrative review decision on a loan application (`APPROVED`, `REJECTED`, or `MANUAL_REVIEW`). Enforces status transition guards (cannot alter finalized decisions), records an audit log entry with administrator identity and review remarks, and preserves borrower ownership.
  - **Auth**: Bearer JWT (`ADMIN`).
  - **Status**: `200 OK` / `400 Bad Request` / `404 Not Found`
