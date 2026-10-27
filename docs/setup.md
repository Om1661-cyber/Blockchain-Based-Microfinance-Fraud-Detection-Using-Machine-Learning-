# System Setup & Deployment Guide

## 1. Quickstart with Docker Compose (Recommended)

The fastest way to spin up the entire production-grade stack (PostgreSQL 15, Foundry Anvil EVM, FastAPI backend with outbox worker, and Nginx frontend) is via Docker Compose:

```bash
docker compose up --build
```

- **Frontend Application**: [http://localhost:3000](http://localhost:3000)
- **FastAPI API & Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Prometheus Metrics**: [http://localhost:8000/metrics](http://localhost:8000/metrics)
- **Foundry EVM JSON-RPC**: `http://localhost:8545`

---

## 2. Local Native Development Setup

### Prerequisites
- **Python**: 3.12 or 3.13
- **Node.js**: v20+ & npm
- **PostgreSQL**: 15+ running on port 5432
- **Foundry**: `forge` and `anvil` installed (`curl -L https://foundry.paradigm.xyz | bash && foundryup`)

---

### Step 1: Start Local EVM Blockchain (Anvil)
In a separate terminal:
```bash
anvil --chain-id 31337 --port 8545
```

---

### Step 2: Compile & Deploy Smart Contract (Foundry)
```bash
cd blockchain
# 1. Run Foundry unit tests
forge test -vvv --gas-report

# 2. Deploy v2 smart contract to Anvil
python deploy.py
```
*The deployer automatically syncs contract ABI and updates `blockchain/deployments/anvil.json`.*

---

### Step 3: Configure & Start Backend
```bash
cd backend

# 1. Create and activate virtual environment
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment settings
cp .env.example .env
# Edit .env: ensure DATABASE_URL, BLOCKCHAIN_CONTRACT_ADDRESS, and security keys are set

# 4. Run database migrations
alembic upgrade head

# 5. Start FastAPI application server with live reload
uvicorn app.main:app --reload --port 8000
```

---

### Step 4: Seed Demo Data & Role Accounts
In the project root, populate production-realistic profiles, verified KYC, Self-Help Groups, and on-chain anchored loans:
```bash
python scripts/seed_data.py
```

#### Demo User Credentials:
| Role | Email | Password |
|---|---|---|
| **Borrower** | `borrower@janseva.org` | `BorrowerPass123!` |
| **Loan Officer** | `officer@janseva.org` | `OfficerPass123!` |
| **Auditor** | `auditor@janseva.org` | `AuditorPass123!` |
| **Regulator** | `regulator@janseva.org` | `RegulatorPass123!` |
| **Administrator** | `admin@janseva.org` | `AdminPass123!` |

---

### Step 5: Start Frontend Application
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:5173](http://localhost:5173) in your browser.

---

## 3. Running Automated Test Suites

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

## 4. Tamper Detection Demonstration

To observe how the smart contract's cryptographic anchor catches unauthorized database modifications:
```bash
python scripts/seed_data.py --tamper-demo
```
This utility:
1. Recomputes the canonical SHA-256 hash of an anchored loan and confirms verification passes against the smart contract.
2. Directly executes an unauthorized SQL `UPDATE` modifying the loan amount by +INR 50,000.
3. Re-runs verification, proving the off-chain/on-chain hash mismatch is detected instantly.
4. Restores the database record to its original state.
