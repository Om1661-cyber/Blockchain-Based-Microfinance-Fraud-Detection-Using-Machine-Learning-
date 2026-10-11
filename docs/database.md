# PostgreSQL Database Architecture & Schema Documentation

## 1. Database Purpose & System Role
PostgreSQL serves as the primary operational and transactional datastore for the **Blockchain-Based Microfinance Fraud Detection** platform.

It maintains relational integrity across borrowers, loan applications, ML fraud risk scores, blockchain transaction references, and system audit logs.

### Layer Separation & Data Privacy Principles:
- **Operational State**: Stored in PostgreSQL (`users`, `loan_applications`, `audit_logs`).
- **ML Artifacts**: The machine learning model is **never** serialized into relational tables; it resides as an immutable versioned artifact (`ml/models/fraud_model.pkl`) with prediction metadata tracked in `fraud_predictions`.
- **Blockchain Data Minimization**: Personally identifiable information (PII)—including names, emails, income, and detailed financials—remains strictly **off-chain** in PostgreSQL. Only the deterministic cryptographic hash (`application_hash`), `loan_id`, `risk_score`, and status decisions are published to the smart contract.

---

## 2. Database Environment
- **Database Engine**: PostgreSQL 18.6 (x64)
- **Database Name**: `microfinance_fraud`
- **Default Port**: `5432`
- **ORM / Driver**: SQLAlchemy 2.0+ with `psycopg2-binary`
- **Migration Manager**: Alembic 1.20+

---

## 3. Configuration & Connection String
Connection settings are loaded securely from environment variables using `pydantic-settings`:

```env
DATABASE_URL="postgresql+psycopg2://username:password@localhost:5432/microfinance_fraud"
```

> **Security Rule**: Real database credentials are never committed to version control. The `.env` file is excluded via `.gitignore`, and a sanitised template is provided in `backend/.env.example`.

---

## 4. Entity-Relationship Architecture

```
User (users)
  │
  ├── 1:N ──> LoanApplication (loan_applications)
  │             │
  │             ├── 1:1 ──> FraudPrediction (fraud_predictions)
  │             ├── 1:N ──> BlockchainTransaction (blockchain_transactions)
  │             └── 1:N ──> AuditLog (audit_logs)
  │
  └── 1:N ──> AuditLog (audit_logs)
```

---

## 5. Table Specifications

### 5.1 `users`
Stores system accounts for role-based access control (`BORROWER`, `ADMIN`).
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY | Unique user ID |
| `name` | VARCHAR(120) | NOT NULL | User full name |
| `email` | VARCHAR(255) | UNIQUE, INDEXED, NOT NULL | Account email address |
| `password_hash` | VARCHAR(255) | NOT NULL | Bcrypt password hash (never plaintext) |
| `role` | ENUM | NOT NULL, DEFAULT 'BORROWER' | `BORROWER` or `ADMIN` |
| `created_at` | TIMESTAMP | NOT NULL | Registration timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### 5.2 `loan_applications`
Stores borrower loan requests and financial risk attributes matching Phase 3 features.
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY | Application ID |
| `user_id` | INTEGER | FOREIGN KEY (`users.id`), INDEXED, NOT NULL | Borrower reference |
| `age` | INTEGER | CHECK (`18 <= age <= 100`), NOT NULL | Borrower age |
| `loan_amount` | FLOAT | CHECK (`loan_amount > 0`), NOT NULL | Requested principal in USD |
| `loan_duration_months`| INTEGER | CHECK (`loan_duration_months > 0`), NOT NULL | Tenure (3, 6, 12, 18, 24, 36) |
| `monthly_income` | FLOAT | CHECK (`monthly_income > 0`), NOT NULL | Monthly income in USD |
| `employment_type` | VARCHAR(50) | NOT NULL | Salaried, Self-Employed, etc. |
| `existing_loans` | INTEGER | CHECK (`existing_loans >= 0`), NOT NULL | Active loan count |
| `previous_defaults` | INTEGER | CHECK (`previous_defaults >= 0`), NOT NULL | Default history count |
| `credit_score` | INTEGER | CHECK (`300 <= credit_score <= 850`), NOT NULL| Microfinance credit rating |
| `recent_applications`| INTEGER | CHECK (`recent_applications >= 0`), NOT NULL | Inquiries in last 90 days |
| `repayment_history` | VARCHAR(50) | NOT NULL | Excellent, Good, Fair, Poor, Critical |
| `status` | ENUM | INDEXED, NOT NULL, DEFAULT 'PENDING'| Triage status |
| `created_at` | TIMESTAMP | NOT NULL | Submission timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Status update timestamp |

**Status Lifecycle**:
- `PENDING`: Newly submitted, awaiting ML scoring.
- `APPROVED_FOR_PROCESSING`: Low-risk score (`< 30`), eligible for automated disbursement.
- `MANUAL_REVIEW`: Moderate-risk score (`30 <= score < 70`), requires credit officer review.
- `FRAUD_REVIEW`: High-risk score (`>= 70`), flagged for investigation.
- `APPROVED`: Disbursed.
- `REJECTED`: Declined.

### 5.3 `fraud_predictions`
Stores ML fraud scoring outputs from `ml/predict.py`.
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY | Prediction record ID |
| `loan_application_id`| INTEGER | FOREIGN KEY (`loan_applications.id`), UNIQUE, INDEXED, NOT NULL | 1:1 application link |
| `fraud_probability` | FLOAT | CHECK (`0.0 <= p <= 1.0`), NOT NULL | Probability from ML model |
| `risk_score` | FLOAT | CHECK (`0.0 <= score <= 100.0`), NOT NULL | Calibrated score ($p \times 100$) |
| `risk_level` | ENUM | INDEXED, NOT NULL | `LOW`, `MEDIUM`, `HIGH` |
| `model_version` | VARCHAR(50) | NOT NULL, DEFAULT 'fraud-model-v1' | Version tag of ML model |
| `created_at` | TIMESTAMP | NOT NULL | Inference timestamp |

### 5.4 `blockchain_transactions`
Audit table storing on-chain receipts for cryptographic verification.
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY | Record ID |
| `loan_application_id`| INTEGER | FOREIGN KEY (`loan_applications.id`), INDEXED, NULLABLE | 1:N loan link |
| `transaction_hash` | VARCHAR(66) | INDEXED, NULLABLE | EVM transaction hash (`0x...`) |
| `contract_address` | VARCHAR(42) | NULLABLE | Ethereum smart contract address |
| `blockchain_network` | VARCHAR(50) | NULLABLE, DEFAULT 'Remix VM / Local EVM'| Network name |
| `blockchain_loan_id` | INTEGER | NULLABLE | On-chain indexed loan ID |
| `application_hash` | VARCHAR(66) | NULLABLE | keccak256 canonical hash |
| `recorded_at` | TIMESTAMP | NOT NULL | Blockchain timestamp |

### 5.5 `audit_logs`
Tamper-evident operational audit trail.
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY | Audit log entry ID |
| `user_id` | INTEGER | FOREIGN KEY (`users.id`), INDEXED, NULLABLE | Actor who triggered event |
| `loan_application_id`| INTEGER | FOREIGN KEY (`loan_applications.id`), INDEXED, NULLABLE | Associated loan (if any) |
| `action` | VARCHAR(100) | NOT NULL | Action name (e.g. `LOAN_SUBMITTED`) |
| `description` | TEXT | NOT NULL | Human-readable log details |
| `created_at` | TIMESTAMP | NOT NULL | Log creation timestamp |

---

## 6. Cascade & Data Retention Rules
- **No Orphaned Audits**: `audit_logs.loan_application_id` and `audit_logs.user_id` are configured with `ondelete="SET NULL"` so that administrative audit logs are never deleted even if an application or user is removed.
- **Blockchain Preservation**: `blockchain_transactions.loan_application_id` uses `ondelete="SET NULL"` so immutable on-chain audit history remains recorded off-chain.
- **Strict Loan Retention**: `loan_applications.user_id` uses `ondelete="RESTRICT"` to prevent deletion of user accounts that have active or historical loan applications.

---

## 7. Migration Commands

```powershell
# Check current migration revision
py -3.13 -m alembic current

# View migration history
py -3.13 -m alembic history

# Generate new migration when models change
py -3.13 -m alembic revision --autogenerate -m "migration description"

# Apply migrations
py -3.13 -m alembic upgrade head
```

---

## 8. Database Verification Commands

Run the automated connectivity and schema validator:
```powershell
py -3.13 backend/test_db_connection.py
```
