# JanSeva Microfinance: System Architecture Specification

## 1. High-Level Architecture Overview

The JanSeva platform combines a high-throughput, cloud-native asynchronous backend, an explainable machine learning risk engine, a joint-liability microfinance credit model, and an immutable Ethereum EVM smart contract ledger.

```mermaid
flowchart TD
    subgraph Clients["Presentation Layer (React 19 / Vite / Tailwind)"]
        UI_Borrower["Borrower Portal\n(Loan App, DPDP Center, MetaMask EIP-712)"]
        UI_Officer["Loan Officer Portal\n(KYC Review, Underwriter Queue, SHG)"]
        UI_Auditor["Auditor & Regulator Portal\n(Immutable Audit Logs, Hash Verifier)"]
    end

    subgraph Gateway["API Gateway & Application Server (FastAPI 0.115)"]
        Middleware["Security Headers | Request ID Tracing | Logging | Prometheus Metrics"]
        AuthService["Auth & RBAC\n(Token Rotation, Brute-Force Lockout)"]
        LoanEngine["Loan State Machine\n(Separation of Duties, SHG Multi-Borrower Rules)"]
        MLService["Calibrated ML Engine\n(Random Forest + Isotonic Calibration + Isolation Forest)"]
        PrivacyService["DPDP 2023 Engine\n(Consent Registry, Portability Export, Cryptographic Anonymization)"]
        OutboxQueue["PostgreSQL Transactional Outbox\n(blockchain_outbox)"]
    end

    subgraph Storage["Persistence Layer (PostgreSQL 15)"]
        DB_Users[("users & refresh_tokens")]
        DB_KYC[("borrower_profiles (AES-256-GCM Encrypted)")]
        DB_Loans[("loan_applications & fraud_predictions")]
        DB_Audit[("audit_logs & user_consents")]
    end

    subgraph Worker["Background Asynchronous Services"]
        OutboxWorker["Blockchain Outbox Worker\n(Serialized Nonces, EIP-1559, Retry Backoff)"]
        Reconciler["Event Reconciliation Service\n(Smart Contract Drift Detector)"]
    end

    subgraph Blockchain["Decentralized Settlement Layer (EVM)"]
        SC["MicrofinanceLoanRegistry.sol v2\n- 5-State Machine\n- Append-Only History\n- EIP-712 Oracle Signer\n- EIP-712 Borrower Consent\n- 2-Step Multi-Sig Admin"]
    end

    Clients -->|HTTPS / REST / JWT| Middleware
    Middleware --> AuthService
    Middleware --> LoanEngine
    LoanEngine --> MLService
    LoanEngine --> Storage
    LoanEngine -->|Atomic SQL Commit| OutboxQueue
    OutboxQueue -.->|Polled by| OutboxWorker
    OutboxWorker -->|EIP-1559 Tx| SC
    Reconciler -.->|Event Sync| SC
```

---

## 2. Layered Subsystems

### 2.1. Presentation Layer (React 19, Vite, TailwindCSS)
- **Role-Aware UI**: Dynamic navigation adapting for `BORROWER`, `LOAN_OFFICER`, `AUDITOR`, `REGULATOR`, and `ADMIN`.
- **Borrower Experience**:
  - `ApplyLoan.jsx`: Clean, un-biased application strictly accepting applicant financial parameters; zero self-reported credit bureau fields.
  - `KYCSubmission.jsx`: Customer Due Diligence portal with document uploads, instant client feedback, and real-time review status.
  - `ApplicationDetails.jsx`: Interactive 5-state lifecycle stepper, side-by-side off-chain vs on-chain privacy visualizer, and MetaMask EIP-712 consent signing.
  - `PrivacyCenter.jsx`: DPDP Act 2023 compliance center allowing consent revocation, JSON data archive export, and irreversible anonymization.
- **Underwriting & Review Queue**:
  - `ReviewerQueue.jsx`: Underwriter workspace displaying algorithmic risk tiers, Isolation Forest anomaly flags, credit limit overrides, and **Separation of Duties enforcement** (disabling action buttons if the officer verified KYC).
- **Auditor & Regulator Workspace**:
  - `AuditLogViewer.jsx`: Filterable, paginated audit log table with severity badges and actor attribution.
  - Cryptographic verification modal comparing current database state against the smart contract anchor.

---

### 2.2. Application Server (FastAPI, Python 3.13)
- **Asynchronous Concurrency**: Built with Starlette ASGI event loop capable of exceeding 1,200 RPS on lightweight routes.
- **Enterprise Security Middleware**:
  - `SecurityHeadersMiddleware`: Enforces `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Strict-Transport-Security`, and OWASP headers.
  - `StructuredLoggingMiddleware`: Generates standardized JSON logs with unique `request_id` correlation across microservices.
  - Prometheus metrics collector exposing real-time operational counters at `/metrics`.
- **Separation of Duties Engine**:
  - Intercepts loan approval and rejection requests. If `profile.kyc_verified_by == current_user.id`, the operation is aborted with HTTP 403 Forbidden.
- **Server-Side Financial Rules Engine**:
  - Derives credit history, past defaults, debt-to-income (DTI), installment-to-income (ITI), and cross-institution active borrowing limits server-side.

---

### 2.3. Explainable Machine Learning Subsystem
- **3-Tier Fraud Classification**:
  - Random Forest Classifier with Isotonic Probability Calibration (`CalibratedClassifierCV`).
  - Strict classification thresholds: `LOW` (< 0.25), `MEDIUM` (0.25 - 0.70), `HIGH` (> 0.70).
- **Unsupervised Anomaly Detection**:
  - Isolation Forest trained on clean applicant distributions flags multivariate feature outliers independently of supervised classification labels.
- **Fairness & Demographic Parity**:
  - Audited against disparate impact thresholds across gender, marital status, and rural/urban demographics.
- **Model Governance**:
  - Artifact versioning with cryptographic SHA-256 weight hashing. The model hash is embedded into every on-chain transaction anchor.

---

### 2.4. Cryptographic Blockchain & Settlement Subsystem
- **Contract Architecture (`MicrofinanceLoanRegistry.sol`)**:
  - **State Machine**: Enforces valid transitions (`PENDING` -> `APPROVED`/`REJECTED` -> `DISBURSED` -> `CLOSED`/`DEFAULTED`). Rejects invalid or out-of-order state transitions.
  - **Append-Only History**: Stores snapshot arrays (`LoanSnapshot[]`) for each loan, recording status, hash, actor, timestamp, and review remarks.
  - **EIP-712 Oracle Signer**: Verifies cryptographic signatures from the ML server before anchoring risk ratings.
  - **EIP-712 Borrower Consent**: Validates non-repudiable consent signatures signed by the borrower's Ethereum address.
  - **Two-Step Role Transfer & Multi-Sig**: Prevents single-key admin loss or rogue key takeovers via 2-step admin transfer and multi-signature operations for scoring signer rotations and borrower blacklisting.

---

### 2.5. Transactional Outbox Pattern & Reliability Worker
- **The Problem Solved**: Calling external blockchain nodes synchronously inside HTTP request handlers causes high latency (> 2s), timeout errors, and distributed state inconsistency (e.g., database commits but blockchain transaction fails).
- **The Outbox Solution**:
  1. The API endpoint commits the loan application and an `outbox` record (`BlockchainOutbox`) within a single ACID PostgreSQL transaction.
  2. The HTTP response returns immediately to the client (< 50ms).
  3. A background daemon (`BlockchainWorker`) polls pending outbox entries, serializes EVM account nonces using thread locks, calculates EIP-1559 gas prices, signs, broadcasts, and waits for network receipts.
  4. On failure, transactions retry with exponential backoff up to 5 attempts before being flagged for manual intervention in the dead-letter queue.
