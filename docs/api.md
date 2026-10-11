# REST API Specifications

The FastAPI backend exposes interactive Swagger documentation at `http://localhost:8000/docs`.

## 1. Authentication (`/api/auth`)
- `POST /api/auth/register` — Register borrower or admin account.
- `POST /api/auth/login` — Authenticate and receive JWT bearer token.
- `GET /api/auth/me` — Retrieve current authenticated profile.

## 2. Loan Management (`/api/loans`)
- `POST /api/loans` — Submit loan application, execute ML risk scoring, and queue/record blockchain audit record.
- `GET /api/loans` — List applications (filtered to current user for borrowers, all applications for admins).
- `GET /api/loans/{loan_id}` — Detailed view of application.

## 3. Fraud Prediction (`/api/fraud`)
- `POST /api/fraud/predict/{loan_id}` — Re-run or trigger inference for specific application.
- `GET /api/fraud/{loan_id}` — Retrieve fraud score, risk level, and explainability metrics.

## 4. Blockchain & Verification (`/api/blockchain`)
- `GET /api/blockchain/{loan_id}` — Retrieve on-chain transaction hash and metadata.
- `GET /api/blockchain/verify/{loan_id}` — Check on-chain hash integrity against current database state.

## 5. Admin (`/api/admin`)
- `GET /api/admin/metrics` — Aggregated counts by risk tier, status, and fraud alerts.
- `PATCH /api/admin/loans/{loan_id}/decision` — Update review status (`APPROVED`, `MANUAL_REVIEW`, `REJECTED`).
