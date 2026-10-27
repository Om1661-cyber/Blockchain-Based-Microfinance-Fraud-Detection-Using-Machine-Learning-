# REST API Reference & Endpoint Specifications

The JanSeva FastAPI application exposes OpenAPI 3.1 documentation at `/docs` (Swagger UI) and `/redoc` (ReDoc).

---

## 1. Authentication & Session Security (`/api/auth`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `POST` | `/api/auth/register` | Public | Register new user account (defaults to `BORROWER`). |
| `POST` | `/api/auth/login` | Public | Authenticate with email/password; returns short-lived JWT access token and rotating refresh token cookie. Account locks after 5 consecutive failed attempts. |
| `POST` | `/api/auth/refresh` | Public | Rotate refresh token, emitting new access/refresh pair with replay-attack detection. |
| `GET` | `/api/auth/me` | Authenticated | Retrieve authenticated user profile with role and verification flags. |
| `POST` | `/api/auth/password` | Authenticated | Update user password with complexity validation. |

---

## 2. Customer Due Diligence & KYC (`/api/kyc`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `POST` | `/api/kyc/submit` | `BORROWER` | Submit encrypted personal KYC identity data (Aadhaar/PAN encrypted via AES-256-GCM; blind index HMAC generated). |
| `GET` | `/api/kyc/me` | `BORROWER` | Fetch current borrower KYC submission status and verification badge. |
| `GET` | `/api/kyc/pending` | `LOAN_OFFICER`, `ADMIN` | Retrieve queue of pending KYC verifications awaiting manual review. |
| `POST` | `/api/kyc/verify/{user_id}` | `LOAN_OFFICER`, `ADMIN` | Approve or reject KYC profile. Sets `kyc_verified_by` (activating Separation of Duties lock). |

---

## 3. Loan Lifecycle & State Machine (`/api/loans`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `POST` | `/api/loans` | `BORROWER` | Submit new loan application. Automatically executes ML scoring, Isolation Forest anomaly checks, financial rule calculations, and outbox enqueue. |
| `GET` | `/api/loans` | Authenticated | List loans. Filtered to owned loans for borrowers; full portfolio for officers/auditors/admins. Supports `status` filter query. |
| `GET` | `/api/loans/{id}` | Owner, Staff | Fetch complete loan details including ML predictions and lifecycle timestamps. |
| `POST` | `/api/loans/{id}/decision` | `LOAN_OFFICER`, `ADMIN` | Record underwriter decision (`APPROVED` or `REJECTED`). **Enforces Separation of Duties**: 403 Forbidden if officer verified applicant KYC. |
| `POST` | `/api/loans/{id}/disburse` | `LOAN_OFFICER`, `ADMIN` | Transition approved loan to `DISBURSED` state. |
| `POST` | `/api/loans/{id}/close` | `LOAN_OFFICER`, `ADMIN` | Transition active loan to `CLOSED` or `DEFAULTED`. |

---

## 4. Fraud Intelligence & Explainability (`/api/fraud`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `GET` | `/api/fraud/{loan_id}` | Owner, Staff | Fetch calibrated risk score (0-100), probability (0.0-1.0), and anomaly detection flags. |
| `GET` | `/api/fraud/{loan_id}/explain` | Owner, Staff | Compute transparent feature-level attributions, top risk factors, and mitigators. |
| `GET` | `/api/fraud/fairness` | `AUDITOR`, `REGULATOR`, `ADMIN` | Run demographic parity and disparate impact analysis across protected applicant categories. |

---

## 5. Joint-Liability Self-Help Groups (`/api/groups`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `POST` | `/api/groups/create` | `BORROWER`, Staff | Create new Self-Help Group (SHG) joint-liability circle. |
| `POST` | `/api/groups/join` | `BORROWER` | Join existing SHG by group ID. |
| `GET` | `/api/groups/my` | `BORROWER` | View active group membership, co-borrowers, and joint credit score. |
| `GET` | `/api/groups/{id}` | Staff, Member | Inspect group profile and member repayment histories. |

---

## 6. Blockchain Audit & Cryptographic Anchoring (`/api/blockchain`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `GET` | `/api/blockchain/verify/{loan_id}` | Authenticated | Cryptographically verify off-chain loan record against immutable smart contract hash. |
| `GET` | `/api/blockchain/history/{loan_id}` | Authenticated | Query on-chain `getLoanHistory(loanId)` returning complete append-only snapshot array. |
| `GET` | `/api/blockchain/consent-message/{loan_id}`| Owner, Admin | Get EIP-712 typed data struct for MetaMask `eth_signTypedData_v4`. |
| `POST` | `/api/blockchain/consent/{loan_id}` | Owner, Admin | Submit borrower's EIP-712 signature; verified via `ecrecover` and anchored on-chain. |
| `GET` | `/api/blockchain/borrower-check/{user_id}` | Staff | Query cross-institution on-chain borrower registry for active loans across all MFIs. |
| `POST` | `/api/blockchain/reconcile` | `AUDITOR`, `ADMIN` | Trigger event reconciliation pass comparing smart contract logs with local database. |

---

## 7. Compliance Audit Logs (`/api/audit`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `GET` | `/api/audit/logs` | `AUDITOR`, `REGULATOR`, `ADMIN` | Stream paginated, filterable audit trail logs with severity levels and actor IDs. |
| `GET` | `/api/audit/logs/{loan_id}` | Staff | Fetch specific audit logs associated with a given loan ID. |

---

## 8. India DPDP Act 2023 & GDPR Privacy (`/api/privacy`)

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `POST` | `/api/privacy/consent` | `BORROWER` | Register or update granular statutory consent agreements. |
| `GET` | `/api/privacy/export` | `BORROWER` | Export machine-readable JSON data archive (Right to Data Portability). |
| `POST` | `/api/privacy/anonymize` | `BORROWER` | Execute cryptographically sound personal data erasure (Right to Erasure). |

---

## 9. Observability & System Probes

| Method | Endpoint | Access | Summary |
|---|---|---|---|
| `GET` | `/health` | Public | Lightweight liveness probe returning `{"status": "ok"}`. |
| `GET` | `/ready` | Public | Deep readiness probe checking PostgreSQL, EVM RPC, and ML pipeline health. |
| `GET` | `/metrics` | Public / Monitor | Scrapes Prometheus operational counters and histograms. |
