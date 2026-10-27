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

---

## Phase 3: Calibrated ML Pipeline, Anomaly Detection & Model Governance

### 1. Dual-Stage Architecture: Credit Default Risk vs. Behavioral Anomaly Detection
- **Decision:** Decoupled probabilistic default risk from behavioral anomaly detection. Stage 1 estimates credit default risk via a calibrated classifier (`fraud_model.pkl`). Stage 2 computes an unsupervised behavioral anomaly score via `IsolationForest` (`anomaly_model.pkl`) analyzing debt load, velocity spikes, and loan-to-income mismatch. Composite score = $0.65 \times \text{CreditRisk} + 0.35 \times \text{AnomalyScore}$.
- **Rationale:** A borrower may have high credit default risk due to poverty (which is credit risk, not intentional fraud), or low default risk but anomalous burst behavior (potential identity syndicate or loan stacking). Separating the concepts provides clearer actionable signals to underwriters.

### 2. Probability Calibration via CalibratedClassifierCV
- **Decision:** Fitted classifiers are wrapped with `CalibratedClassifierCV(method="sigmoid", cv=5)` to guarantee empirical reliability of predicted default probabilities. Validated via Brier score loss (0.1316) and reliability diagrams (`ml/results/calibration_curve.png`).
- **Rationale:** Raw decision forest or uncalibrated probabilities tend to be overconfident or poorly scaled near boundaries. Calibrated probabilities represent genuine empirical frequencies required for cost-matrix optimization.

### 3. Cost-Matrix Threshold Optimization
- **Decision:** Replaced arbitrary 30/70 thresholds with cost-matrix optimization derived in `ml/train.py`:
  - Cost(FN - Missed Fraud): ₹25,000 (principal write-off)
  - Cost(FP - Manual Review): ₹1,500 (underwriting friction & investigator time)
  - Optimal probability boundary evaluated across $t \in [0.05, 0.95]$ to minimize total operational loss.
  - Derived thresholds persisted in `model_metadata.json` and dynamically loaded by backend `Settings.effective_risk_threshold_low` and `Settings.effective_risk_threshold_high`.
- **Rationale:** Operational decisions must reflect financial asymmetry: an undetected fraudulent loan costs orders of magnitude more than manual review friction. Hardcoded academic thresholds fail to minimize institution loss.

### 4. Algorithmic Fairness Audit & Compliance
- **Decision:** Created `ml/fairness.py` measuring approval rates, positive rates, and false-positive rates (FPR) across age cohorts (<25, 25-45, >45) and employment sectors. Enforced the Equal Credit Opportunity Act (ECOA) and US EEOC Four-Fifths (80%) disparate impact standard (Disparate Impact Ratio >= 0.80).
- **Rationale:** Ensures fair lending practices, preventing automated discriminatory bias against vulnerable demographics such as youth borrowers or informal agricultural workers.

### 5. Distribution Drift Monitoring (PSI & KS Test)
- **Decision:** Implemented `ml/monitor.py` calculating Population Stability Index (PSI) and Kolmogorov-Smirnov (KS) statistics comparing inference feature distributions against the training baseline. Flags moderate (PSI >= 0.10) and critical (PSI >= 0.25) distribution drift.
- **Rationale:** Detects macro-economic shifts, population changes, and seasonal variations before model degradation compromises risk decisions.

### 6. Cryptographic Model Governance
- **Decision:** Computed deterministic SHA-256 hashes for the model artifact, dataset, and anomaly model. Stored `model_version` ("fraud-model-v2") and `model_hash` in `model_metadata.json` and persisted them in PostgreSQL on every `fraud_predictions` record.
- **Rationale:** Guarantees end-to-end provenance and auditability. Underwriters and regulators can cryptographically prove which model version and weights generated every historical decision.

---

## Phase 4: Production Smart Contract Architecture (Foundry & OpenZeppelin v5)

### 1. Framework Choice: Foundry over Hardhat
- **Decision:** Selected Foundry (`forge`, `cast`, `anvil`) for contract compilation, testing, and fuzzing over Hardhat.
- **Rationale:** 
  1. Foundry executes tests directly in EVM bytecode via Forge without JavaScript/TypeScript serialization overhead, completing 22 unit and fuzz suites in ~35ms.
  2. Built-in property-based fuzzing (256 runs per test) thoroughly validates invariant boundary conditions and state transition security.
  3. Native integration with Anvil local dev node matching production test environments.

### 2. Role-Based Access Control and Two-Step Admin Transfer
- **Decision:** Replaced simple single-owner modifier with OpenZeppelin `AccessControl` declaring distinct granular roles:
  - `DEFAULT_ADMIN_ROLE` & `ADMIN_ROLE`: High-level configuration, pause/unpause, and multi-sig proposals.
  - `RECORDER_ROLE`: Submitting new loans and recorded state snapshots (authorized backend services).
  - `REVIEWER_ROLE`: Approving/rejecting loan state changes and participating in 2-of-2 multi-sig approvals.
  - `AUDITOR_ROLE`: Read-only verification and compliance inspections.
  Admin transfers enforce a 2-step ceremony (`transferAdmin` then `acceptAdmin`) to eliminate accidental transfers to invalid addresses.

### 3. Comprehensive Loan Lifecycle State Machine & Append-Only History
- **Decision:** Implemented an explicit 8-stage state machine (`Submitted`, `UnderReview`, `Approved`, `Rejected`, `Disbursed`, `Repaying`, `Defaulted`, `Closed`). Stored an append-only array of state snapshots (`_loanHistory[loanId]`) emitting `LoanStatusChanged(loanId, from, to, newHash, actor, timestamp)`.
- **Rationale:** Replaces static single-hash records with complete temporal audit trails. Regulators and underwriters can inspect the exact progression of every loan throughout its lifetime.

### 4. Cross-Institution Borrower Registry with HMAC Identity Hashes
- **Decision:** Added an on-chain ledger indexed by `bytes32 identityHash` (HMAC-SHA256 of national ID) tracking active loans, total loans, defaults, and blacklist status across all participating lenders.
- **Rationale:** Enables cross-institution fraud detection (preventing simultaneous borrowing across microfinance lenders) without storing or revealing any plaintext personal identity data on the public/consortium blockchain.

### 5. EIP-712 Cryptographic Signatures (Oracle Scoring & Borrower Consent)
- **Decision:** Implemented typed data hashing under EIP-712:
  - `recordScoredLoan`: Verifies an off-chain signature from the registered oracle service (`SCORING_SIGNER_KEY`) over `(loanId, applicationHash, riskLevel, modelHash, nonce, deadline)`.
  - `recordBorrowerConsent`: Accepts an optional EIP-712 signature directly from the borrower's MetaMask wallet over `(loanId, applicationHash)` proving explicit consent under data protection regulations.
- **Rationale:** Guarantees authenticity of ML risk assessments, prevents tampering with risk ratings between inference and anchoring, and provides non-repudiation of borrower consent.

### 6. Two-of-Two Multi-Signature Protection for Sensitive Operations
- **Decision:** Critical administrative actions—blacklisting an identity or rotating the oracle scoring signer address—require two distinct approvals from accounts holding `ADMIN_ROLE` or `REVIEWER_ROLE`.
- **Rationale:** Protects against single-key compromise or rogue administrator behavior from unilaterally modifying scoring authorities or blacklisting borrowers.

---

## Phase 5: Backend Blockchain Integration (Transactional Outbox & EIP-712)

### 1. Versioned Salted Canonical Hashing (v1 vs v2)
- **Decision:** Enhanced `generate_canonical_application_hash` to use HMAC-SHA256 keyed with server secret `HASH_HMAC_KEY` (version 2), incorporating loan lifecycle `status` and cryptographic `model_hash`. Maintained legacy plain SHA-256 (version 1) to allow historical transaction verification.
- **Rationale:** Plain SHA-256 over low-entropy fields (amounts, tenures, integers) is susceptible to dictionary and rainbow table inversion. Keyed HMAC guarantees pre-image resistance while anchoring both risk model weights and lifecycle stages.

### 2. Transactional Outbox Pattern for Zero-Divergence Anchoring
- **Decision:** Implemented `blockchain_outbox` table and `BlockchainWorker`. Business changes (loan creation, status decision, disbursement, repayment, default) write outbox entries inside the identical atomic database transaction. An asynchronous background worker submits transactions, awaits receipts, and commits `CONFIRMED` states with exponential backoff ($2^{\text{attempts}}$ seconds, max 5 attempts).
- **Rationale:** Direct synchronous RPC calls in HTTP requests cause DB/chain divergence if the EVM node stalls or HTTP timeouts occur. The outbox pattern guarantees at-least-once on-chain delivery without stalling API clients.

### 3. Event-Driven Blockchain Reconciliation Engine
- **Decision:** Created `ReconciliationService` reading `LoanStatusChanged` logs since `last_reconciled_block` (persisted in `blockchain_sync_state`). Automatically verifies that on-chain states correspond to PostgreSQL database records, marks lingering outbox rows confirmed, and flags discrepancies via `AuditLog`.
- **Rationale:** Guarantees eventual consistency even across node crashes, network partitions, or manual on-chain interventions.

### 4. Nonce Serialization & EIP-1559 Dynamic Fee Markets
- **Decision:** Serialized transaction dispatch using a process-wide threading Lock (`_nonce_lock`), calculating dynamic EIP-1559 gas parameters (`maxFeePerGas`, `maxPriorityFeePerGas`) based on latest block base fee, with automatic fallback for legacy networks.
- **Rationale:** High-throughput microfinance loan submissions can trigger `replacement transaction underpriced` or nonce race conditions if nonces are fetched concurrently.

### 5. Dedicated EIP-712 Oracle Scoring Key Separation
- **Decision:** Separated the transaction relayer account (`BLOCKCHAIN_PRIVATE_KEY`) from the risk scoring oracle authority (`SCORING_SIGNER_KEY`). The backend signs `RiskScore` struct hashes under EIP-712 with nonces and 1-hour deadlines before on-chain dispatch.
- **Rationale:** Defense-in-depth: Even if a relayer or node is compromised, risk scores cannot be forged without the isolated oracle scoring key.

### 6. Off-Chain Borrower Consent Cryptographic Verification
- **Decision:** Added `GET /api/blockchain/consent-message/{loan_id}` and `POST /api/blockchain/consent/{loan_id}`. Borrowers sign an EIP-712 `BorrowerConsent` message via MetaMask, which the backend cryptographically verifies against their linked wallet before storing and passing to the contract.
- **Rationale:** Enforces explicit, non-repudiable consent under data protection regulations (DPDP Act / GDPR) prior to credit bureau inquiry or on-chain anchoring.

### 7. Cross-Institution Borrower Registry Hook
- **Decision:** Before approving any loan, `loan_service.py` queries `contract.functions.checkBorrower(identityHash)` using the borrower's national ID HMAC. Rejects blacklisted borrowers and flags loans exceeding active loan thresholds across institutions.
- **Rationale:** Prevents over-indebtedness and loan stacking across microfinance institutions without revealing private borrower identity.

### 8. KeyProvider Abstraction & Multi-Network Profiles
- **Decision:** Introduced `KeyProvider` interface with `EnvKeyProvider` (masking keys in string representations and logs) and documented stubs for AWS KMS and HashiCorp Vault. Configured network profiles (`anvil`, `sepolia`, `amoy`, `besu`) with block explorer transaction linking.
- **Rationale:** Allows frictionless enterprise migration to hardware security modules (HSMs) and public testnets without code refactoring.

---

## Phase 6: Security Hardening, RBAC, Privacy (DPDP Act), and Health Probes

### 1. Granular Role-Based Access Control (RBAC)
- **Decision:** Extended `UserRole` enum with `LOAN_OFFICER`, `AUDITOR`, and `REGULATOR` alongside existing `BORROWER` and `ADMIN`.
  - `BORROWER`: Submits KYC, applies for loans, signs EIP-712 consent, exports personal data, and requests erasure.
  - `LOAN_OFFICER`: Reviews queue, checks cross-institution risk, issues approval/rejection decisions with notes.
  - `AUDITOR`: Read-only access to system audit logs, ML model explanations, fairness audits, and blockchain reconciliation states.
  - `REGULATOR`: Read-only aggregate metrics, cross-institution reporting, and compliance audit trail inspection.
  - `ADMIN`: Full system administrative controls including contract management, user role provisioning, and multi-sig operations.
- **Rationale:** Minimizes privilege exposure in accordance with the principle of least privilege required by financial regulatory frameworks (RBI / GDPR / DPDP Act).

### 2. Separation of Duties Enforcement
- **Decision:** Implemented automated conflict detection in `loan_service.apply_admin_decision`: A loan officer who reviewed or approved a borrower's KYC verification (`profile.kyc_verified_by == officer.id`) is strictly forbidden from approving or rejecting that borrower's loan application (HTTP 403 Forbidden).
- **Rationale:** Prevents insider fraud, collusion, and unauthorized credit allocation by requiring independent pairs of eyes for identity verification and capital disbursement.

### 3. Rotating Refresh Tokens & Cryptographic Replay Protection
- **Decision:** Implemented short-lived JWT access tokens (15 minutes) coupled with rotating refresh tokens stored as SHA-256 hashes in `refresh_tokens`. Every `/api/auth/refresh` invocation revokes the existing refresh token, emits a newly generated replacement, and records a lineage trail. If a revoked token is ever presented again, the system detects a token theft replay attack, revokes the entire family, and emits a high-severity security audit event.
- **Rationale:** Mitigates the impact of credential theft on client machines while avoiding plaintext token exposure in database breaches.

### 4. Account Lockout & Brute-Force Rate Limiting
- **Decision:** Added `failed_login_attempts` counter and `locked_until` timestamp to `User` table. Five consecutive failed authentication attempts automatically lock the account for 15 minutes, returning HTTP 429 Too Many Requests. Successful login resets the failure counter to 0.
- **Rationale:** Defends borrower and staff accounts against online password-guessing attacks.

### 5. HTTP Security Headers Middleware
- **Decision:** Added `SecurityHeadersMiddleware` enforcing OWASP security standards: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 1; mode=block`, `Strict-Transport-Security: max-age=31536000; includeSubDomains`, and `Referrer-Policy: strict-origin-when-cross-origin`.
- **Rationale:** Shields the single-page application against clickjacking, MIME-sniffing, and cross-site scripting vulnerabilities.

### 6. India DPDP Act 2023 & GDPR Privacy Compliance Engine
- **Decision:** Created dedicated `/api/privacy` endpoints:
  - `POST /api/privacy/consent`: Records timestamped granular consent agreements (e.g., `DATA_PROCESSING`, `CREDIT_BUREAU_INQUIRY`, `BLOCKCHAIN_ANCHORING`) in `user_consents`.
  - `GET /api/privacy/export`: Generates complete JSON archive of all personal data, loan records, KYC profiles, and consent histories (Right to Data Portability).
  - `POST /api/privacy/anonymize`: Executes cryptographically sound erasure (Right to Erasure). Redacts personal identifiers in `users` and re-encrypts KYC profiles with anonymous placeholders. Crucially, canonical financial features and on-chain HMAC hashes remain intact and mathematically verifiable.
- **Rationale:** Ensures strict compliance with India's Digital Personal Data Protection (DPDP) Act 2023 and EU GDPR without violating the immutable audit guarantees of the blockchain registry.

### 7. Production Health & Readiness Probes
- **Decision:** Added standard cloud-native health probes:
  - `GET /health`: Ultra-lightweight liveness probe returning HTTP 200 `{"status": "ok"}` for container orchestrators (Kubernetes / Docker Compose).
  - `GET /ready`: Deep readiness probe verifying active PostgreSQL database connectivity, Ethereum EVM RPC responsiveness (`w3.is_connected()`), and ML fraud model weight availability (`fraud_model.pipeline is not None`). Returns HTTP 503 if any dependency is degraded.
- **Rationale:** Prevents traffic routing to uninitialized or disconnected backend pods during deployment rollouts or infrastructure restarts.

---

## Phase 7: Frontend Overhaul, Reviewer Queue, EIP-712 Consent, and Vitest

### 1. Removal of Self-Reported Credit History
- **Decision:** Purged all user-entered inputs for CIBIL/credit scores, repayment history, existing loan count, and past defaults from `ApplyLoan.jsx`. The application strictly requests legitimate borrower variables (monthly income, requested tenure, loan amount, purpose, employment category, age, group ID).
- **Rationale:** Prevents applicant self-reporting bias and fraudulent manipulation of creditworthiness metrics, which must strictly be derived server-side.

### 2. Underwriter Review Queue with Separation of Duties Guards
- **Decision:** Created `ReviewerQueue.jsx` for `LOAN_OFFICER` and `ADMIN`. Displays applications flagged for manual or fraud scrutiny with ML risk tiers, anomaly scores, triggered rule flags, and cross-institution registry checks. If the current underwriter previously verified the applicant's KYC, approval and rejection controls are disabled with an explicit warning banner explaining the Separation of Duties policy.
- **Rationale:** Empowers underwriters with high-signal risk telemetry while structurally preventing self-approval insider fraud.

### 3. Interactive EIP-712 Borrower Consent Workflow
- **Decision:** Integrated off-chain EIP-712 consent signing directly into `ApplicationDetails.jsx`. Borrowers connect their MetaMask wallet and trigger `eth_signTypedData_v4` over the structured loan data. The signature is submitted to `/api/blockchain/consent/{id}` and anchored to the smart contract without incurring Ethereum gas fees for the borrower.
- **Rationale:** Guarantees non-repudiation and complies with statutory consent mandates under the DPDP Act 2023.

### 4. Lifecycle Timeline Stepper & History Visualization
- **Decision:** Replaced static status text with an interactive stepper and snapshot timeline displaying each state transition (`PENDING` -> `REVIEW` -> `APPROVED` / `REJECTED` -> `DISBURSED` -> `CLOSED` / `DEFAULTED`), recording actor ID, timestamp, and clickable transaction hash linking to the network block explorer.
- **Rationale:** Delivers audit transparency and clear operational status visibility to borrowers, underwriters, and compliance auditors.

### 5. Cryptographic Privacy Visualizer & DPDP Self-Service Center
- **Decision:** Built `PrivacyCenter.jsx` allowing borrowers to audit granted consents, download their portable data archive in JSON format, and trigger irreversible personal data redaction (Right to Erasure). In `ApplicationDetails.jsx`, a side-by-side architecture diagram visualizes private off-chain data (encrypted PII) versus public on-chain data (cryptographic HMAC hash, risk code, model version hash).
- **Rationale:** Demystifies blockchain privacy for non-technical borrowers and demonstrates legal compliance with data minimization standards.

### 6. Component Unit & Integration Testing with Vitest
- **Decision:** Configured Vitest, jsdom, and React Testing Library (`npm test`). Built comprehensive test suites verifying authentication flows, role-based navigation, exclusion of self-reported fields, underwriter modal validation, and mocked EIP-712 MetaMask wallet interaction.
- **Rationale:** Prevents frontend regressions and guarantees build integrity across development and CI/CD pipelines.

---

## Phase 8: Operations, Containerization, Observability, and Production Readiness Audit

### 1. Prometheus Telemetry & Request ID Correlation Middleware
- **Decision:** Implemented `StructuredLoggingMiddleware` and custom Prometheus metrics collector (`/metrics`):
  - Emits structured JSON access logs with a unique UUID `request_id` attached to every incoming HTTP request and propagated back via the `X-Request-ID` response header.
  - Collects operational counters and histograms: `http_requests_total`, `http_request_duration_seconds`, `fraud_predictions_total`, `fraud_prediction_latency_seconds`, `blockchain_outbox_queue_depth`, and `blockchain_transactions_total`.
- **Rationale:** Delivers cloud-native observability for Grafana dashboards, APM tools, and automated alerting, while enabling rapid incident triage across microservices via distributed tracing headers.

### 2. Multi-Role Demo Seeding & Interactive Tamper-Audit Verification
- **Decision:** Built `scripts/seed_data.py` to initialize:
  - Five distinct role credentials (`BORROWER`, `LOAN_OFFICER`, `AUDITOR`, `REGULATOR`, `ADMIN`).
  - Self-Help Group (SHG) joint-liability structure with leader assignment.
  - Full loan portfolio covering all lifecycle states (`APPROVED`, `MANUAL_REVIEW`, `FRAUD_REVIEW`, `PENDING`).
  - Automated outbox queue processing anchoring all transactions to the local EVM smart contract.
  - Built-in `--tamper-demo` mode simulating an unauthorized database SQL `UPDATE` to demonstrate how on-chain cryptographic hashes detect off-chain record tampering immediately.
- **Rationale:** Enables instant developer onboarding, automated regression demos, and tangible proof of blockchain audit integrity for institutional stakeholders.

### 3. Production Dockerization & Single-Command Docker Compose
- **Decision:** Created multi-stage `Dockerfile` configurations for both backend and frontend, paired with root `docker-compose.yml`:
  - `backend/Dockerfile`: Multi-stage Debian slim image running as non-root `appuser`, pre-compiling native C-extensions and running Alembic migrations automatically on startup via `entrypoint.sh`.
  - `frontend/Dockerfile`: Multi-stage build compiling React/Vite assets and serving via Nginx Alpine with custom SPA routing, API reverse proxying, and gzip compression.
  - `docker-compose.yml`: Coordinates PostgreSQL 15, Foundry Anvil EVM, FastAPI backend, and Nginx frontend with health check dependencies and zero configuration overhead (`docker compose up --build`).
- **Rationale:** Eliminates "works on my machine" discrepancies and provides an immutable, portable release artifact suitable for cloud container services (AWS ECS, Google Cloud Run, Kubernetes).

### 4. Comprehensive CI/CD Pipeline
- **Decision:** Configured `.github/workflows/ci.yml` running three parallel quality gates on every push and pull request:
  - Job 1 (`backend-test`): Pytest suite with live PostgreSQL service container, code coverage, and flake8 static security analysis.
  - Job 2 (`smart-contract-test`): Foundry toolchain compiling contracts, executing 22 Forge unit tests, and verifying gas reports.
  - Job 3 (`frontend-test`): Node 20 environment executing Vitest component tests and verifying error-free Vite production bundling.
- **Rationale:** Enforces continuous automated verification so that regressions in backend logic, smart contract math, or UI state management are caught before merging to production branches.

### 5. Standardized Concurrency & Gas Performance Benchmarking
- **Decision:** Developed Locust load testing harness (`tests/load/locustfile.py`), standalone HTTPX benchmark runner (`tests/load/run_benchmark.py`), and published `docs/PERFORMANCE.md` incorporating Foundry gas reports.
- **Rationale:** Establishes empirical SLAs for request throughput, P95/P99 latency, and Ethereum L2 gas economics under high concurrent microfinance transaction loads.
