# JanSeva: Production-Grade Microfinance Fraud Detection & Blockchain Audit Platform

A full-stack, enterprise-grade microfinance lending platform combining **Explainable Machine Learning fraud risk inference**, an **EVM smart contract audit trail**, **Joint-Liability Self-Help Lending Groups (SHGs)**, **India DPDP Act 2023 compliance**, and **strict Separation of Duties underwriting governance**.

---

## 1. System Architecture

```mermaid
flowchart TD
    subgraph Clients["Presentation Layer (React 19 / Vite / Tailwind)"]
        UI_Borrower["Borrower Portal\n- Apply (Clean Inputs)\n- DPDP Privacy Center\n- MetaMask EIP-712 Consent"]
        UI_Officer["Loan Officer Portal\n- KYC Review\n- Underwriting Queue\n- Separation of Duties Guard"]
        UI_Auditor["Auditor & Regulator Portal\n- Immutable Audit Logs\n- Cryptographic Hash Verifier\n- Prometheus Telemetry"]
    end

    subgraph Backend["Application & Gateway Layer (FastAPI 0.115 / Python 3.13)"]
        Middleware["Security Headers | Request-ID Tracing | Prometheus Metrics"]
        AuthModule["RBAC & Security\n- Token Rotation & Replay Trap\n- Brute-Force Lockout"]
        LoanModule["Loan State Machine\n- Separation of Duties Engine\n- Joint-Liability Group Rules"]
        MLModule["ML Risk & Anomaly Engine\n- Calibrated Random Forest\n- Isolation Forest Anomaly Detector\n- SHAP Feature Attributions"]
        PrivacyModule["DPDP 2023 Engine\n- Consent Registry\n- Data Portability Export\n- Cryptographic Erasure"]
        OutboxQueue["PostgreSQL Outbox Table\n(Atomic Commit)"]
    end

    subgraph Persistence["Persistence & Security Layer (PostgreSQL 15)"]
        DB_Users[("users & refresh_tokens")]
        DB_KYC[("borrower_profiles\nAES-256-GCM + Blind HMAC")]
        DB_Loans[("loan_applications &\nfraud_predictions")]
        DB_Audit[("audit_logs & user_consents")]
    end

    subgraph Worker["Background Asynchronous Services"]
        OutboxWorker["Blockchain Outbox Worker\n- Nonce Serialization\n- EIP-1559 Dynamic Fees\n- Exponential Backoff & DLQ"]
        Reconciler["Event Reconciliation Service\n- Smart Contract Drift Detector"]
    end

    subgraph Settlement["Decentralized Settlement Layer (EVM)"]
        SC["MicrofinanceLoanRegistry.sol v2\n- 5-State Machine\n- Append-Only History\n- EIP-712 Oracle Signer\n- EIP-712 Borrower Consent\n- 2-Step Multi-Sig Admin"]
    end

    Clients -->|HTTPS / REST / JWT| Middleware
    Middleware --> AuthModule
    Middleware --> LoanModule
    LoanModule --> MLModule
    LoanModule --> Persistence
    LoanModule -->|Atomic Commit| OutboxQueue
    OutboxQueue -.->|Polled by| OutboxWorker
    OutboxWorker -->|EIP-1559 Tx| SC
    Reconciler -.->|Log Sync| SC
```

---

## 2. Key Production Features

1. **Separation of Duties (SoD)**:
   - A loan officer who verified an applicant's KYC identity is strictly prohibited from approving or rejecting that applicant's loan (`HTTP 403 Forbidden`).
2. **Zero Self-Reported Credit Bureau Data**:
   - Borrowers only supply legitimate applicant variables (income, requested amount, tenure, purpose, employment, age). All CIBIL scores, repayment histories, and past defaults are derived server-side.
3. **Calibrated ML & Anomaly Detection**:
   - 3-tier risk classification using Random Forest calibrated with Isotonic Regression (`LOW` < 0.25, `MEDIUM` 0.25–0.70, `HIGH` > 0.70).
   - Paired with an unsupervised **Isolation Forest** detecting multivariate feature anomalies and **SHAP** linear log-odds explainability.
4. **Smart Contract v2 (`MicrofinanceLoanRegistry.sol`)**:
   - Enforces a 5-state lifecycle (`PENDING` -> `APPROVED`/`REJECTED` -> `DISBURSED` -> `CLOSED`/`DEFAULTED`).
   - Append-only `LoanSnapshot` temporal history array.
   - **EIP-712 Oracle Signer**: Verifies cryptographic signatures from the ML server before anchoring risk ratings.
   - **EIP-712 Borrower Consent**: Validates non-repudiable consent signatures signed by the borrower's wallet.
5. **Transactional Outbox Pattern**:
   - Eliminates synchronous blockchain RPC latency. Database state and outbox events commit in a single ACID transaction; an asynchronous daemon serializes nonces, computes EIP-1559 fees, and anchors transactions.
6. **India DPDP Act 2023 & GDPR Privacy Compliance**:
   - AES-256-GCM encryption for national IDs (Aadhaar/PAN) with blind HMAC indexing.
   - Granular statutory consent registry, complete JSON data portability download, and irreversible cryptographic data redaction (Right to Erasure) that preserves on-chain hash integrity.
7. **Session Defense & Token Rotation**:
   - 15-minute JWT access tokens paired with rotating SHA-256 refresh tokens. Replay detection revokes compromised token lineages; account lockout after 5 consecutive failed logins.
8. **Cloud-Native Observability**:
   - Prometheus metrics collector (`/metrics`), UUID request correlation (`X-Request-ID`), and structured JSON access logs.

---

## 3. Single-Command Quickstart (Docker Compose)

Spin up PostgreSQL 15, Foundry Anvil EVM, FastAPI backend with outbox worker, and Nginx frontend with a single command:

```bash
docker compose up --build
```

- **Frontend Portal**: [http://localhost:3000](http://localhost:3000)
- **API Documentation (Swagger UI)**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Prometheus Metrics**: [http://localhost:8000/metrics](http://localhost:8000/metrics)
- **EVM JSON-RPC (Anvil)**: `http://localhost:8545`

---

## 4. Demo User Accounts (5 Roles)

Populate all role accounts, Self-Help Groups, verified KYC profiles, and multi-state anchored loans:
```bash
python scripts/seed_data.py
```

| Role | Email Address | Password | Permissions & Dashboard |
|---|---|---|---|
| **Borrower** | `borrower@janseva.org` | `BorrowerPass123!` | Apply for loans, view risk explainability, sign EIP-712 consent, DPDP privacy portal |
| **Loan Officer** | `officer@janseva.org` | `OfficerPass123!` | KYC verification, underwriter review queue, credit decisions (with SoD lock) |
| **Auditor** | `auditor@janseva.org` | `AuditorPass123!` | Read-only access to tamper-proof audit logs, on-chain hash verifier, fairness audit |
| **Regulator** | `regulator@janseva.org` | `RegulatorPass123!` | Statutory oversight, cross-institution registry checks, anonymized DPDP export audits |
| **Administrator** | `admin@janseva.org` | `AdminPass123!` | Full governance, role provisioning, outbox reconciliation, smart contract admin |

---

## 5. Tamper Detection Demonstration

Demonstrate how the immutable blockchain audit anchor catches unauthorized database modifications:

```bash
python scripts/seed_data.py --tamper-demo
```

### Walkthrough:
1. **Pre-tamper Audit**: Recomputes the canonical SHA-256 hash of a database loan record and compares it to the hash anchored in `MicrofinanceLoanRegistry.sol`. **Result: VALID MATCH**.
2. **Simulated Database Corruption**: Executes an unauthorized SQL `UPDATE`, altering the loan amount by +INR 50,000.
3. **Post-tamper Audit**: Recomputes the canonical hash from the modified database record. **Result: TAMPER DETECTED**. The computed hash differs from the immutable on-chain anchor, proving cryptographic integrity.
4. **Auto-Revert**: Restores the loan amount to its original state.

---

## 6. Local Development Setup

### 1. Start Local Blockchain
```bash
anvil --chain-id 31337 --port 8545
```

### 2. Compile & Deploy Smart Contract
```bash
cd blockchain
forge test -vvv --gas-report
python deploy.py
```

### 3. Start Backend
```bash
cd backend
python -m venv venv
# Windows: .\venv\Scripts\activate | Linux: source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 4. Start Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## 7. Automated Test Suites

### Backend Unit & Integration Tests (102 Tests)
```bash
cd backend
pytest tests -v
```

### Smart Contract Tests & Gas Profiling (22 Tests)
```bash
cd blockchain
forge test -vvv --gas-report
```

### Frontend Vitest Component Tests (11 Tests)
```bash
cd frontend
npm test
```

### Concurrency & Load Benchmark
```bash
python tests/load/run_benchmark.py --concurrency 10 --iterations 30
```

---

## 8. Technology Stack

| Layer | Component | Version / Tools |
|---|---|---|
| **Frontend** | React, Vite, TailwindCSS | React 19, Vite 6, Vitest, Lucide Icons |
| **Backend** | FastAPI, Python | FastAPI 0.115, Python 3.13, Pydantic v2, SQLAlchemy 2.0 |
| **Database** | PostgreSQL | PostgreSQL 15, Alembic Migrations |
| **Machine Learning**| scikit-learn | Random Forest, Isotonic Regression, Isolation Forest, SHAP |
| **Smart Contract** | Solidity, Foundry | Solidity ^0.8.20, Foundry Forge & Anvil, Web3.py 7.6 |
| **Security** | Cryptography | AES-256-GCM, HMAC-SHA256, bcrypt, EIP-712, EIP-1559 |
| **Operations** | Docker, CI/CD | Docker Compose, Nginx Alpine, GitHub Actions |

---

## 9. Documentation Index

- [docs/PRODUCTION_READINESS.md](file:///c:/Users/omson/Downloads/MicroFinance_fraud/docs/PRODUCTION_READINESS.md): Honest production readiness audit, RBI compliance gaps, and deployment prerequisites.
- [docs/PERFORMANCE.md](file:///c:/Users/omson/Downloads/MicroFinance_fraud/docs/PERFORMANCE.md): Latency percentiles, throughput (RPS), and smart contract gas reports.
- [docs/DECISIONS.md](file:///c:/Users/omson/Downloads/MicroFinance_fraud/docs/DECISIONS.md): Complete chronological Architectural Decision Records (ADRs) across Phases 1–8.
- [docs/architecture.md](file:///c:/Users/omson/Downloads/MicroFinance_fraud/docs/architecture.md): Subsystem data flows, outbox worker mechanics, and security architecture.
- [docs/api.md](file:///c:/Users/omson/Downloads/MicroFinance_fraud/docs/api.md): Complete REST endpoint specifications and request schemas.
- [docs/setup.md](file:///c:/Users/omson/Downloads/MicroFinance_fraud/docs/setup.md): Step-by-step native and containerized installation instructions.
