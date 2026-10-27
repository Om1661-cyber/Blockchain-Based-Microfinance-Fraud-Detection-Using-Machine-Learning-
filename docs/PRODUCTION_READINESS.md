# Production Readiness Audit & Deployment Prerequisite Specification

## 1. Executive Summary

This document provides a rigorous, transparent assessment of the **JanSeva Microfinance Fraud Detection and Blockchain Audit Platform**. It explicitly delineates what has achieved **production-grade engineering maturity**, what remains a **prototype/demonstration component**, and the specific **regulatory, security, and infrastructural prerequisites** required before deploying this system to handle live microfinance capital under Indian financial regulations.

---

## 2. Production-Ready Capabilities

The following subsystems have been upgraded, fortified, and validated through exhaustive automated test suites:

| Subsystem | Maturity Status | Production-Grade Implementation Details |
|---|---|---|
| **Separation of Duties** | **Production-Ready** | Structurally enforced in `loan_service.apply_admin_decision`. A loan officer who verified an applicant's KYC identity cannot approve or reject that applicant's loan (HTTP 403 Forbidden). |
| **Tamper-Evident State Machine** | **Production-Ready** | Smart contract enforces 5-state lifecycle (`PENDING` -> `APPROVED`/`REJECTED` -> `DISBURSED` -> `CLOSED`/`DEFAULTED`). Append-only temporal history array guarantees immutable audit trails. |
| **EIP-712 Cryptographic Oracles** | **Production-Ready** | Off-chain ML risk scoring model signs structured typed data (`RiskScore`) with an authorized signer key. Contract validates signature using `ecrecover` before accepting risk levels. |
| **EIP-712 Borrower Consent** | **Production-Ready** | Borrowers cryptographically sign their loan application hash using MetaMask (`eth_signTypedData_v4`). Anchored on-chain for non-repudiation without gas costs to the borrower. |
| **Transactional Outbox Engine** | **Production-Ready** | Database state and outbox events commit within a single atomic PostgreSQL transaction. Dedicated background worker processes queue with serialized nonces, EIP-1559 fees, exponential backoff, and dead-letter safety. |
| **Calibrated ML Pipeline** | **Production-Ready** | 3-tier risk classification using Isotonic Regression probability calibration. Paired with an Isolation Forest anomaly detector, SHAP TreeExplainer feature attributions, and demographic fairness audit tooling. |
| **India DPDP Act 2023 Compliance** | **Production-Ready** | Granular consent registry (`/api/privacy/consent`), complete JSON data portability archive export (`/api/privacy/export`), and irreversible PII anonymization (`/api/privacy/anonymize`) that retains on-chain cryptographic auditability. |
| **Token Rotation & Replay Protection**| **Production-Ready** | 15-minute JWT access tokens paired with rotating refresh tokens stored as SHA-256 hashes. Automated token family revocation on detected replay theft attacks; account lockout after 5 failed logins. |
| **Observability & Health Probes** | **Production-Ready** | Cloud-native `/health` (liveness), `/ready` (dependency checks for DB, RPC, ML), structured JSON access logs with UUID Request-ID tracing, and Prometheus metrics scraping at `/metrics`. |
| **Container & CI Automation** | **Production-Ready** | Multi-stage, non-root Dockerfiles, root `docker-compose.yml`, and 3-job GitHub Actions CI workflow covering backend Pytest, Foundry Forge, and frontend Vitest. |

---

## 3. Mandatory Prerequisites for Live Financial Deployment

Before deploying this application into a live production environment handling real financial funds, the following prerequisites must be fulfilled:

### 3.1. Regulatory Compliance (RBI Digital Lending Guidelines)
- **Direct Account Disbursement**: The Reserve Bank of India (RBI) Digital Lending Guidelines (2022/2023) mandate that all loan disbursements and repayments must execute directly between the borrower's bank account and the Regulated Entity (Bank/NBFC), without passing through third-party pass-through or pool accounts.
- **Key Fact Statement (KFS)**: Integration of automated PDF generation for the standardized Key Fact Statement (including Annual Percentage Rate, repayment schedule, fee breakdowns, and cooling-off periods) before borrower consent execution.
- **Nodal Grievance Redressal**: Formal appointment of a Nodal Grievance Redressal Officer with customer support escalation channels integrated into the user interface.

### 3.2. Cryptographic Key Custody & Hardware Security Modules (HSM)
- **Current State**: Keys (`BLOCKCHAIN_PRIVATE_KEY`, `SCORING_SIGNER_KEY`, `PII_ENCRYPTION_KEY`) are managed via environment variables.
- **Production Requirement**: Keys must be migrated to dedicated Hardware Security Modules (AWS CloudHSM, Google Cloud KMS, or HashiCorp Vault Transit Secrets Engine). Private keys must never reside in container memory or plaintext files; transactions and EIP-712 digests must be signed via remote cryptographic API calls.

### 3.3. Credit Information Company (CIC) Bureau Integration
- **Current State**: Credit profiles and group default histories are simulated and stored in the application database.
- **Production Requirement**: Real-time mTLS integration with at least one authorized Indian credit bureau (TransUnion CIBIL, Equifax, Experian, or CRIF High Mark) to fetch canonical CIR (Credit Information Reports) directly during underwriting.

### 3.4. Public EVM Layer-2 Deployment & Gas Sponsoring
- **Current State**: Operates on a local Anvil node (Chain ID 31337).
- **Production Requirement**:
  - Deploy `MicrofinanceLoanRegistry.sol` to an Ethereum Layer-2 rollup (Polygon zkEVM, Arbitrum One, or Base) to guarantee censorship resistance and decentralization while keeping transaction fees under $0.005.
  - Implement an account abstraction gas relayer (Biconomy, Gelato, or OpenZeppelin Defender Relay) to sponsor transactions for underwriting staff and automate outbox processing.

### 3.5. Edge Security, WAF, & Rate Limiting
- **Current State**: Application provides in-memory login lockout and FastAPI security middlewares.
- **Production Requirement**: Cloudflare Enterprise or AWS WAF deployment providing edge DDoS mitigation, TLS 1.3 termination, bot management, and IP-level rate limiting on public endpoints (`/api/auth/*`).

---

## 4. Known Limitations & Operational Disclaimers

1. **Continuous Model Retraining**:
   - The ML fraud model currently relies on pre-trained weights serialized with scikit-learn 1.6.0. In production, a continuous ML training pipeline (e.g., MLflow + Airflow) is required to ingest 30-day, 60-day, and 90-day loan repayment performance data to mitigate data drift and concept drift.
2. **Distributed Outbox Scaling**:
   - The current background worker runs as an asynchronous background thread within the FastAPI process. In a distributed multi-replica Kubernetes cluster, this must be migrated to a distributed task queue (Celery + Redis or Temporal) with distributed locking (Redis Redlock) to prevent duplicate transaction broadcast.
3. **Legal Disclaimer**:
   - *This software is provided as a reference architecture and technology demonstration. It does not constitute legal, financial, or banking operational advice. Deployment into production requires formal third-party smart contract audits, CERT-In cybersecurity certification, and compliance verification with RBI regulations.*
