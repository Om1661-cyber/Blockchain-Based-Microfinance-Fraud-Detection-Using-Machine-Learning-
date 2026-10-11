# System Setup Guide

## Prerequisites
- Python 3.10 - 3.13+
- Node.js v18+ & npm
- PostgreSQL 14+
- Modern Web Browser (Chrome/Firefox/Brave)

## Component Configuration

### 1. Machine Learning Environment
```bash
cd ml
pip install -r requirements.txt
python generate_dataset.py
python train.py
```

### 2. Backend Setup
```bash
cd backend
python -m venv venv
# On Windows:
venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Configure DATABASE_URL in .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 3. Smart Contract Deployment (Remix IDE)
1. Open [https://remix.ethereum.org](https://remix.ethereum.org)
2. Create `MicrofinanceFraud.sol` in Remix and paste `blockchain/contracts/MicrofinanceFraud.sol`.
3. Compile with Solidity compiler `^0.8.20`.
4. Deploy to Remix VM or Sepolia/Local node.
5. Copy contract address and ABI to `backend/.env`.

### 4. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
