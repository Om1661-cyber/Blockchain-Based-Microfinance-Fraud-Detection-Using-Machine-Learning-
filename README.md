# Blockchain-Based Microfinance Fraud Detection Using Machine Learning and Smart Contracts

A comprehensive full-stack prototype platform that combines **Machine Learning-driven fraud detection & explainability** with an **Ethereum/Solidity smart contract audit layer** for immutable, tamper-evident loan records and cryptographic data verification.

---

> ### ⚠️ Academic & Prototype Notice
> - **Machine Learning:** The risk and fraud detection models are trained and evaluated on synthetic microfinance datasets designed for system demonstration and prototyping.
> - **Explainability Notice:** Feature contributions reflect model log-odds sensitivity and statistical associations in the training data; they do not represent causal proof of real-world borrower fraud. Model probabilities are generated from prototype data and are not independently calibrated against external credit bureau distributions.
> - **Data Privacy & On-Chain Security:** To prevent exposure of personally identifiable information (PII) or sensitive banking details, **no personal or financial data is ever stored on the blockchain ledger**. Only a deterministic 32-byte SHA-256 canonical hash, high-level categorical risk tier (`0=LOW`, `1=MEDIUM`, `2=HIGH`), timestamp, and authorized recorder address are anchored on-chain.

---

## 1. System Overview & Key Features

- **Automated ML Fraud Inference:** Real-time credit risk scoring and fraud probability estimation (Logistic Regression pipeline with median/most-frequent imputation, standard scaling, and one-hot encoding) based on loan parameters, borrower demographics, past defaults, inquiry velocity, and repayment track records.
- **Individual Prediction Explainability:** Transparent linear log-odds decomposition ($z = \beta_0 + \sum \beta_j x_j$) calculating exact positive risk drivers and negative risk mitigating factors for every individual loan application.
- **Admin Review & Decision Workflow:** Full administrative workflow enabling authenticated administrators to review applications, inspect feature explainability drivers, and record decisions (`APPROVED`, `REJECTED`, `MANUAL_REVIEW`) with status transition safeguards and automated audit logging.
- **Real-Time PostgreSQL Platform Metrics:** Aggregated database counts for platform loan applications, review queues, approved/rejected counts, risk tier distributions, and blockchain-anchored volumes.
- **Solidity Smart Contract Audit Ledger (`MicrofinanceLoanRegistry.sol`):** Anchors immutable cryptographic fingerprints of loan applications onto an Ethereum Virtual Machine (EVM) blockchain.
- **Cryptographic Tamper Detection:** Generates a deterministic canonical SHA-256 hash from off-chain PostgreSQL data and cross-checks it against the smart contract anchor in real-time, detecting retroactive database alterations.
- **Role-Based Access Control (RBAC):**
  - **Borrower Portal:** Submit microfinance loan applications, track review status, view individual risk evaluations & feature explanations, and verify blockchain audit integrity.
  - **Admin Dashboard:** Platform-wide loan monitoring, real-time metrics, review decisions, Anvil EVM blockchain node telemetry, smart contract anchoring (`POST /api/blockchain/register/{loan_id}`), and cryptographic verification.

---

## 2. System Architecture & Workflow

```
[Borrower / React UI]                [Admin Dashboard / React UI]
        │                                      │
        ▼ (REST / JWT)                         ▼ (REST / JWT)
┌─────────────────────────────────────────────────────────────┐
│                 FastAPI Backend Gateway                     │
│  ├── Authentication & RBAC (bcrypt / PyJWT)                 │
│  ├── Loan Application Lifecycle & Decision Engine           │
│  ├── Real-Time ML Inference & Explainability Service        │
│  ├── Real PostgreSQL Metrics Aggregation Engine             │
│  └── Web3.py Smart Contract Bridge                          │
└──────────────┬───────────────────────────────┬──────────────┘
               │                               │
               ▼                               ▼
┌──────────────────────────────┐ ┌──────────────────────────────┐
│     PostgreSQL Database      │ │      Local EVM Node (Anvil)  │
│  (Users, Applications,       │ │  (MicrofinanceLoanRegistry   │
│   Predictions, Audit Logs)   │ │   Deterministic SHA-256)     │
└──────────────────────────────┘ └──────────────────────────────┘
```

### End-to-End Workflow:
1. **Application Submission:** Borrower submits loan parameters via the React web portal.
2. **Persistence & Auditing:** FastAPI backend validates data and persists it in PostgreSQL (`loan_applications`).
3. **ML Inference:** The model evaluates features (`income`, `amount`, `credit_score`, `defaults`, etc.) to produce fraud probability, risk score (0–100), and tier (`LOW`, `MEDIUM`, `HIGH`).
4. **Transparent Explainability:** Model decomposes log-odds decision function into exact per-feature contributions, identifying top risk drivers and mitigators.
5. **Admin Review & Decision:** Authenticated administrator reviews borrower profile and explainability breakdown, then records an approval, rejection, or manual review flag.
6. **Canonical Hashing:** A normalized, deterministic string is constructed and hashed using SHA-256.
7. **Blockchain Anchoring:** Administrator anchors the canonical hash and categorical risk level to `MicrofinanceLoanRegistry.sol` via signed Web3 transaction.
8. **Tamper-Evident Verification:** Borrowers, administrators, and auditors can independently verify that PostgreSQL data exactly matches the immutable on-chain cryptographic anchor. Any alteration in PostgreSQL immediately triggers a tamper detection warning.

---

## 3. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite 6, React Router v6, Axios, Lucide React, Custom Responsive CSS |
| **Backend** | Python 3.13+, FastAPI, SQLAlchemy, Alembic, Pydantic v2, PyJWT, bcrypt, Web3.py |
| **Machine Learning** | scikit-learn, Logistic Regression, Random Forest, Pandas, NumPy, Joblib |
| **Blockchain** | Solidity (^0.8.20), Foundry Anvil EVM (Chain ID 31337), py-solc-x, Web3.py |
| **Database** | PostgreSQL 14+ |

---

## 4. Project Directory Structure

```
MicroFinance_fraud/
├── backend/
│   ├── app/
│   │   ├── api/                 # REST endpoints (auth, loans, fraud, blockchain, admin)
│   │   ├── blockchain/          # Compiled ABI assets
│   │   ├── core/                # Configuration, security (JWT/hashing), dependencies
│   │   ├── database/            # SQLAlchemy database engine and session
│   │   ├── models/              # Domain models (User, LoanApplication, FraudPrediction, etc.)
│   │   ├── schemas/             # Pydantic validation schemas
│   │   ├── services/            # Business logic (auth, loan, fraud, blockchain)
│   │   └── main.py              # FastAPI application entrypoint
│   ├── alembic/                 # Database migrations
│   ├── tests/                   # Pytest test suite (auth, blockchain, loans, admin, explain, e2e, tamper)
│   ├── create_admin.py          # Admin provisioning CLI utility
│   ├── test_db_connection.py    # Database connection & schema verification script
│   └── requirements.txt         # Backend Python dependencies
├── blockchain/
│   ├── contracts/
│   │   └── MicrofinanceLoanRegistry.sol   # Authoritative smart contract
│   ├── ABI/                     # Authoritative contract ABI
│   └── deploy.py                # Automated compilation and deployment to Anvil
├── frontend/
│   ├── src/
│   │   ├── components/          # Reusable UI (Navbar, ProtectedRoute)
│   │   ├── context/             # AuthContext (JWT session management)
│   │   ├── pages/               # Views (Dashboard, ApplyLoan, Applications, Details, Login, Register)
│   │   ├── services/            # Axios API client (auth, loan, fraud, blockchain, admin)
│   │   ├── App.jsx              # Main router and layout
│   │   └── index.css            # Custom design system and CSS tokens
│   ├── package.json
│   └── vite.config.js
├── ml/
│   ├── data/                    # Training dataset
│   ├── models/                  # Serialized ML model and metadata JSON
│   ├── generate_dataset.py      # Dataset generation script
│   ├── preprocessing.py         # Feature preprocessor pipeline
│   ├── train.py                 # Model training pipeline
│   ├── evaluate.py              # Evaluation metrics and ROC-AUC curves
│   └── predict.py               # Inference helper
└── docs/                        # Architecture, database, blockchain, and API documentation
```

---

## 5. Prerequisites

Ensure the following tools are installed on your machine:
- **Python 3.13+** (with `pip`)
- **Node.js v18+ & npm**
- **PostgreSQL 14+**
- **Foundry (Anvil)** (available in `foundry_v1.8.3_win32_amd64` or on system PATH)

---

## 6. Setup & Execution Guide

### Step 1: Start the Local EVM Blockchain Node (Anvil)
Start Anvil on port `8545` with chain ID `31337`:

```powershell
& "C:\Users\omson\Downloads\Projects\foundry_v1.8.3_win32_amd64\anvil.exe" --port 8545 --chain-id 31337
```
*(Leave this terminal running in the background)*

---

### Step 2: Deploy the Authoritative Smart Contract
Deploy `MicrofinanceLoanRegistry.sol` to the local Anvil chain using the automated deployment script:

```powershell
py -3.13 blockchain\deploy.py
```
> **Output:** Deploys contract to `0x5FbDB2315678afecb367f032d93F642f64180aa3` (configured in `backend/.env`).

---

### Step 3: Configure Database & Start FastAPI Backend

1. **Verify PostgreSQL Connection:**
   Ensure PostgreSQL is running on `localhost:5432` with database `microfinance_fraud`:
   ```powershell
   py -3.13 backend\test_db_connection.py
   ```

2. **Provision Admin Account (if needed):**
   ```powershell
   py -3.13 backend\create_admin.py --name "System Administrator" --email "admin@example.com" --password "AdminPass123"
   ```

3. **Start FastAPI Backend Server:**
   ```powershell
   py -3.13 -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
   ```
   - **Backend API:** [http://127.0.0.1:8000](http://127.0.0.1:8000)
   - **Interactive API Documentation (Swagger):** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

### Step 4: Start the React Frontend

```powershell
cd frontend
npm run dev
```
- **Web Portal:** [http://localhost:5173](http://localhost:5173)

---

## 7. Default Demo Accounts

| Role | Email | Password | Permissions & Dashboard |
| :--- | :--- | :--- | :--- |
| **System Admin** | `admin@example.com` | `AdminPass123` | Platform oversight, real PostgreSQL metrics, loan decision controls (Approve/Reject/Manual Review), smart contract anchoring |
| **Borrower** | *Register directly on web UI* | Any valid password (min 8 chars) | Loan application submission, personal evaluation outcomes, explainability risk drivers, blockchain verification checks |

---

## 8. REST API Reference

The interactive OpenAPI/Swagger specification is available at `http://127.0.0.1:8000/docs`.

| Endpoint | Method | Role | Description |
| :--- | :--- | :--- | :--- |
| `/api/auth/register` | `POST` | Public | Register new borrower account |
| `/api/auth/login` | `POST` | Public | Authenticate user and obtain JWT token |
| `/api/auth/me` | `GET` | Authenticated | Retrieve authenticated user profile |
| `/api/auth/admin-check` | `GET` | Admin | Verify administrator privilege |
| `/api/loans/` | `POST` | Borrower | Submit loan application & execute ML scoring |
| `/api/loans/` | `GET` | Authenticated | List loans (own loans for Borrower; all for Admin) |
| `/api/loans/{id}` | `GET` | Authenticated | Get full application & risk evaluation details |
| `/api/fraud/{loan_id}` | `GET` | Authenticated | Retrieve ML prediction details for a loan |
| `/api/fraud/{loan_id}/explain` | `GET` | Authenticated | Transparent individual feature contribution breakdown |
| `/api/fraud/predict/{loan_id}` | `POST` | Admin Only | Trigger ML re-evaluation |
| `/api/blockchain/status` | `GET` | Public | Get Anvil connection and contract readiness |
| `/api/blockchain/{loan_id}` | `GET` | Authenticated | Retrieve on-chain transaction metadata |
| `/api/blockchain/register/{loan_id}` | `POST` | **Admin Only** | Anchor canonical hash to smart contract |
| `/api/blockchain/verify/{loan_id}` | `GET` | Authenticated | Cross-verify database state against smart contract |
| `/api/admin/metrics` | `GET` | **Admin Only** | Real aggregated PostgreSQL platform metrics |
| `/api/admin/loans/{loan_id}/decision` | `PATCH` | **Admin Only** | Make review decision (`APPROVED`, `REJECTED`, `MANUAL_REVIEW`) |

---

## 9. Testing & Quality Assurance

### Automated Backend Tests
Run the comprehensive test suite across all 7 test suites:

```powershell
py -3.13 -m pytest backend\tests
```
**Test Results: 60/60 Tests Passing (100% Pass Rate)**
- `test_auth.py` (16 tests) — Registration, JWT login, tokens, password hashing, RBAC.
- `test_loans.py` (6 tests) — Loan submissions, database insertions, ML link, isolation.
- `test_blockchain.py` (14 tests) — Deterministic hash, ABI loading, Anvil Web3 integration, contract registration, verification.
- `test_admin.py` (10 tests) — Admin decision workflow, status transitions, audit log recording, real PostgreSQL metrics aggregations.
- `test_explainability.py` (8 tests) — Mathematical consistency of log-odds feature contributions, risk drivers, mitigators, disclaimers.
- `test_e2e_workflow.py` (1 test) — Full end-to-end integration flow from borrower login to smart contract verification.
- `test_tamper_demonstration.py` (5 tests) — Cryptographic tamper detection proving modified off-chain fields trigger verification alerts.

### Frontend Production Build
Validate production compilation and asset bundling:

```powershell
cd frontend
npm run build
```
*(Built in ~2 seconds, zero errors)*

---

## 10. Machine Learning Pipeline Details

The selected model artifact is stored at [`ml/models/fraud_model.pkl`](file:///c:/Users/omson/Downloads/Projects/MicroFinance_fraud/ml/models/fraud_model.pkl), with metadata in [`ml/models/model_metadata.json`](file:///c:/Users/omson/Downloads/Projects/MicroFinance_fraud/ml/models/model_metadata.json).

- **Selected Model:** Logistic Regression (ROC-AUC: `0.8166`, F1-Score: `0.6088`).
- **Features evaluated:** Age, Loan Amount, Duration (months), Monthly Income, Employment Type, Existing Loans, Previous Defaults, Credit Score, Recent Inquiries, Repayment History.
- **Explainability Method:** Linear Log-Odds Decomposition ($\beta_j \cdot x_j^{\text{trans}}$).
- **Outputs:** Fraud Probability `[0.0, 1.0]`, Risk Score `[0, 100]`, and Risk Tier (`LOW`, `MEDIUM`, `HIGH`).


## Wallet Integration

Authenticated borrowers and administrators can link a MetaMask address from the navigation bar. Linking requires a short-lived, one-time backend challenge signed with MetaMask; the backend verifies the signature before saving the address. This establishes control of the wallet address without exposing a private key. It does not change the existing backend-signed blockchain audit transaction flow.

After pulling these changes, run `alembic upgrade head` from `backend/`, configure MetaMask for the Anvil local network (RPC `http://127.0.0.1:8545`, chain ID `31337`), and set `VITE_BLOCKCHAIN_CHAIN_ID=31337` in `frontend/.env` if needed.
