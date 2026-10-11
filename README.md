# Blockchain-Based Microfinance Fraud Detection Using Machine Learning and Smart Contracts

A comprehensive full-stack prototype platform that combines **Machine Learning-driven fraud detection** with an **Ethereum/Solidity smart contract audit layer** for immutable, tamper-evident loan records and cryptographic data verification.

---

> ### ⚠️ Academic & Prototype Notice
> - **Machine Learning:** The risk and fraud detection models are trained and evaluated on synthetic microfinance datasets designed for system demonstration and prototyping.
> - **Data Privacy & On-Chain Security:** To prevent exposure of personally identifiable information (PII) or sensitive banking details, **no personal or financial data is ever stored on the blockchain ledger**. Only a deterministic 32-byte SHA-256 canonical hash, high-level risk tier (`0=LOW`, `1=MEDIUM`, `2=HIGH`), timestamp, and authorized recorder address are anchored on-chain.

---

## 1. System Overview & Key Features

- **Automated ML Fraud Inference:** Real-time credit risk scoring and fraud probability estimation (Random Forest & Logistic Regression pipeline) based on loan parameters, borrower demographics, past defaults, and repayment track records.
- **Solidity Smart Contract Audit Ledger (`MicrofinanceLoanRegistry.sol`):** Anchors immutable cryptographic fingerprints of loan applications onto an Ethereum Virtual Machine (EVM) blockchain.
- **Cryptographic Tamper Detection:** Generates a deterministic canonical SHA-256 hash from off-chain PostgreSQL data and cross-checks it against the smart contract anchor in real-time, detecting retroactive database alterations.
- **Strict Role-Based Access Control (RBAC):**
  - **Borrower Portal:** Submit microfinance loan applications, track review status, view individual risk evaluations, and verify blockchain audit integrity.
  - **Admin Dashboard:** Platform-wide loan monitoring, high-risk fraud review queue, live Anvil EVM blockchain node telemetry, smart contract anchoring (`POST /api/blockchain/register/{loan_id}`), and cryptographic verification.

---

## 2. System Architecture & Workflow

```
[Borrower / React UI]                [Admin Dashboard / React UI]
        │                                      │
        ▼ (REST / JWT)                         ▼ (REST / JWT)
┌─────────────────────────────────────────────────────────────┐
│                 FastAPI Backend Gateway                     │
│  ├── Authentication & RBAC (bcrypt / PyJWT)                 │
│  ├── Loan Application Lifecycle Engine                      │
│  ├── Real-Time ML Inference Service                         │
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
4. **Canonical Hashing:** A normalized, deterministic string is constructed and hashed using SHA-256.
5. **Blockchain Anchoring:** An authorized administrator anchors the canonical hash and categorical risk level to the smart contract via signed Web3 transaction.
6. **One-Click Cryptographic Verification:** Auditors and users can verify that PostgreSQL data has not been modified since on-chain anchoring.

---

## 3. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, React Router v6, Axios, Lucide React, Custom Responsive CSS |
| **Backend** | Python 3.13+, FastAPI, SQLAlchemy, Alembic, Pydantic v2, PyJWT, bcrypt, Web3.py |
| **Machine Learning** | scikit-learn, Random Forest Classifier, Pandas, NumPy, Joblib |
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
│   ├── tests/                   # Pytest test suite (auth, blockchain, loans)
│   ├── create_admin.py          # Admin provisioning CLI utility
│   ├── test_db_connection.py    # Database connection & schema verification script
│   └── requirements.txt         # Backend Python dependencies
├── blockchain/
│   ├── contracts/
│   │   ├── MicrofinanceLoanRegistry.sol   # Primary audit ledger contract
│   │   └── MicrofinanceFraud.sol          # Prototype contract
│   ├── ABI/                     # Generated contract ABIs
│   └── deploy.py                # Automated compilation and deployment to Anvil
├── frontend/
│   ├── src/
│   │   ├── components/          # Reusable UI (Navbar, ProtectedRoute)
│   │   ├── context/             # AuthContext (JWT session management)
│   │   ├── pages/               # Views (Dashboard, ApplyLoan, Applications, Details, Login, Register)
│   │   ├── services/            # Axios API client (auth, loan, fraud, blockchain)
│   │   ├── App.jsx              # Main router and layout
│   │   └── index.css            # Custom design system and CSS tokens
│   ├── package.json
│   └── vite.config.js
├── ml/
│   ├── data/                    # Synthetic training dataset
│   ├── models/                  # Serialized ML model and metadata
│   ├── generate_dataset.py      # Dataset generation script
│   ├── preprocessing.py         # Feature transformers
│   ├── train.py                 # Model training pipeline
│   ├── evaluate.py              # Evaluation metrics and ROC-AUC curves
│   └── predict.py               # Standalone inference helper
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

Run each component in a dedicated terminal window or tab.

### Step 1: Start the Local EVM Blockchain Node (Anvil)
Start Anvil on port `8545` with chain ID `31337`:

```powershell
& "C:\Users\omson\Downloads\Projects\foundry_v1.8.3_win32_amd64\anvil.exe" --port 8545 --chain-id 31337
```
*(Leave this terminal running)*

---

### Step 2: Deploy the Smart Contract
Deploy `MicrofinanceLoanRegistry.sol` to the local Anvil chain using the automated deployment script:

```powershell
cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud
py -3.13 blockchain\deploy.py
```
> **Output:** Deploys the contract to address `0x5FbDB2315678afecb367f032d93F642f64180aa3` (configured in `backend/.env`).

---

### Step 3: Configure Database & Start FastAPI Backend

1. **Verify PostgreSQL Connection:**
   Ensure PostgreSQL is running on `localhost:5432` with database `microfinance_fraud`:
   ```powershell
   cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud
   py -3.13 backend\test_db_connection.py
   ```

2. **Provision Admin Account (if needed):**
   ```powershell
   py -3.13 backend\create_admin.py --name "System Administrator" --email "admin@example.com" --password "AdminPass123"
   ```

3. **Start FastAPI Backend Server:**
   ```powershell
   cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud\backend
   py -3.13 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   - **Backend API:** [http://127.0.0.1:8000](http://127.0.0.1:8000)
   - **Interactive API Documentation (Swagger):** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

### Step 4: Start the React Frontend

```powershell
cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud\frontend
npm run dev
```
- **Web Portal:** [http://localhost:5173](http://localhost:5173)

---

## 7. Default Demo Accounts

| Role | Email | Password | Permissions & Dashboard |
| :--- | :--- | :--- | :--- |
| **System Admin** | `admin@example.com` | `AdminPass123` | Platform oversight, high-risk review queue, blockchain ledger telemetry, smart contract anchoring |
| **Borrower** | *Register directly on web UI* or use demo | Any valid password | Loan application submission, personal evaluation outcomes, verification checks |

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
| `/api/blockchain/status` | `GET` | Public | Get Anvil connection and contract readiness |
| `/api/blockchain/{loan_id}` | `GET` | Authenticated | Retrieve on-chain transaction metadata |
| `/api/blockchain/register/{loan_id}` | `POST` | **Admin Only** | Anchor canonical hash to smart contract |
| `/api/blockchain/verify/{loan_id}` | `GET` | Authenticated | Cross-verify database state against smart contract |

---

## 9. Testing & Quality Assurance

### Automated Backend Tests
Run the test suite covering authentication, loan workflows, ML evaluation, and blockchain anchoring:

```powershell
cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud
py -3.13 -m pytest backend\tests
```
*(All 36 test cases pass against active database and Anvil EVM)*

### Frontend Production Build
To validate production compilation and asset bundling:

```powershell
cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud\frontend
npm run build
```

---

## 10. Machine Learning Pipeline Details

The model artifact is stored at [`ml/models/fraud_model.pkl`](file:///c:/Users/omson/Downloads/Projects/MicroFinance_fraud/ml/models/fraud_model.pkl).

To regenerate the synthetic dataset, re-train, and re-evaluate the model:

```powershell
cd c:\Users\omson\Downloads\Projects\MicroFinance_fraud\ml
py -3.13 generate_dataset.py
py -3.13 train.py
py -3.13 evaluate.py
```

- **Features evaluated:** Age, Loan Amount, Duration (months), Monthly Income, Employment Type, Existing Loans, Previous Defaults, Credit Score, Recent Inquiries, Repayment History.
- **Outputs:** Fraud Probability `[0.0, 1.0]`, Risk Score `[0, 100]`, and Risk Tier (`LOW`, `MEDIUM`, `HIGH`).
