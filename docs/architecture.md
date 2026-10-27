# System Architecture

## Architecture Overview
The system follows a layered, decoupled architecture designed for prototype demonstration:

```
[React Frontend]
   │ (REST / JWT)
   ▼
[FastAPI Gateway]
   ├── [Auth Service (bcrypt / JWT)]
   ├── [Loan Service (CRUD / State Engine)]
   ├── [Fraud ML Service (Scikit-Learn Inference)]
   └── [Blockchain Service (Web3.py Client)]
        │                           │
        ▼                           ▼
[PostgreSQL Database]       [EVM Smart Contract]
 (Relational State)          (Immutable Audit Ledger)
```

## Data Flow
1. **Submission**: Borrower submits application via React UI.
2. **Persistence**: FastAPI validates and saves record to PostgreSQL (`loan_applications`).
3. **Inference**: Fraud ML Service passes features into pre-trained pipeline (`preprocessor.pkl` + `fraud_model.pkl`), outputting risk probability (0.00-1.00), score (0-100), and level (`LOW`, `MEDIUM`, `HIGH`).
4. **Hashing**: Canonical keccak256 hash generated from application attributes.
5. **Blockchain Recording**: Web3.py sends `recordLoan` transaction to `MicrofinanceFraud.sol`.
6. **Audit & Confirmation**: Transaction hash returned, audit log recorded, status returned to borrower and admin dashboards.
7. **Tamper Verification**: Hash can be recalculated on-demand and checked against on-chain hash.
