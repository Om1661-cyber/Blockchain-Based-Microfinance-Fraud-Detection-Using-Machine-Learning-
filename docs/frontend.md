# Phase 6: Borrower Frontend UI Documentation

## 1. Overview & Architecture

The borrower-facing frontend provides an intuitive, trustworthy, and responsive Single Page Application (SPA) designed specifically for an **Indian Microfinance** context.

The application allows microfinance borrowers to:
1. Register with secure password confirmation (strictly defaulting to `BORROWER` role).
2. Authenticate and receive cryptographically signed JWT tokens.
3. Access a personalized borrower dashboard with application overview metrics.
4. Fill out a microfinance loan application form containing the exact 10 financial and credit features expected by the Phase 3 Machine Learning pipeline.
5. Track application history and review risk evaluation outcomes once processed.

### Key Architectural Guidelines
- **Zero Fabrication Policy**: The frontend displays **no fabricated risk scores**, **no synthetic ML probabilities**, and **no fake blockchain transaction hashes**. When backend endpoints are scaffolded or processing is pending, clear, neutral informational banners inform the borrower.
- **Indian Microfinance Context**: All currency values are formatted in Indian National Rupees (INR `₹`) with standard Indian numbering formatting (e.g. `₹50,000`), while maintaining exact numeric schemas for backend ingestion.
- **Strict Role Enforcement**: Public registration cannot select administrative privileges. All public registrations default to `BORROWER`.

---

## 2. Technology Stack

- **Framework**: React 18.3 (`react`, `react-dom`)
- **Routing**: React Router v6 (`react-router-dom`)
- **HTTP Client**: Axios 1.7 (`axios`)
- **Build Tooling**: Vite 6.0 (`vite`, `@vitejs/plugin-react`)
- **Design System**: Vanilla CSS with Indian FinTech design tokens (`frontend/src/index.css`)
- **Icons**: Lucide React (`lucide-react`)

---

## 3. Directory Structure

```
frontend/
├── index.html
├── package.json
├── vite.config.js
├── .env
├── .env.example
└── src/
    ├── main.jsx
    ├── App.jsx
    ├── index.css
    ├── components/
    │   ├── Navbar.jsx
    │   └── ProtectedRoute.jsx
    ├── context/
    │   └── AuthContext.jsx
    ├── pages/
    │   ├── Login.jsx
    │   ├── Register.jsx
    │   ├── Dashboard.jsx
    │   ├── ApplyLoan.jsx
    │   ├── Applications.jsx
    │   └── ApplicationDetails.jsx
    └── services/
        └── api.js
```

---

## 4. Routes & Access Control

| Route | Page Component | Access Level | Description |
|---|---|---|---|
| `/login` | `Login.jsx` | Public | Credential authentication with error alert banners. |
| `/register` | `Register.jsx` | Public | Borrower account registration with input validation. |
| `/dashboard` | `Dashboard.jsx` | Protected (`BORROWER`) | Overview metrics, quick actions, and recent applications preview. |
| `/apply-loan` | `ApplyLoan.jsx` | Protected (`BORROWER`) | 10-feature financial loan application form with validation. |
| `/applications` | `Applications.jsx` | Protected (`BORROWER`) | Application records history with status and risk badges. |
| `/applications/:id` | `ApplicationDetails.jsx` | Protected (`BORROWER`) | Complete loan breakdown, ML risk evaluation card, and Phase 8 blockchain notice. |
| `/` | Redirect | Public | Redirects to `/dashboard` if authenticated, or `/login`. |

Unauthenticated requests to any protected route are automatically intercepted by `<ProtectedRoute />` and redirected to `/login`, storing the return destination.

---

## 5. Authentication & State Management

### Authentication Flow
1. User submits credentials on `/login` or registers on `/register`.
2. `authApi.login()` sends `POST /api/auth/login` to the FastAPI backend.
3. Backend verifies credentials against PostgreSQL (bcrypt hash check) and returns a signed JWT access token.
4. `AuthContext` stores the JWT token and user profile in `localStorage` under keys `token` and `user`.
5. On app load, `AuthContext` calls `authApi.getMe()` (`GET /api/auth/me`) to sync active user state.
6. The Axios request interceptor in `services/api.js` automatically attaches `Authorization: Bearer <token>` to all subsequent outgoing HTTP requests.
7. If an API call returns `401 Unauthorized`, the response interceptor automatically purges stored credentials and redirects to `/login`.

---

## 6. Microfinance Loan Application (10 ML Features)

The loan application form collects the exact 10 numerical and categorical features required by the Phase 3 trained model (`fraud_model.pkl`):

| # | Feature Name | Field Label | Data Type | Validation Constraints | Category / Value Options |
|---|---|---|---|---|---|
| 1 | `age` | Borrower Age | Integer | 18 to 100 years | Numerical |
| 2 | `employment_type` | Employment Category | String | Required | `Salaried`, `Self-Employed`, `Daily Wage`, `Informal/Gig`, `Unemployed` |
| 3 | `monthly_income` | Monthly Net Income (₹) | Float | > ₹0 | Numerical |
| 4 | `loan_amount` | Requested Loan Amount (₹) | Float | > ₹0 | Numerical |
| 5 | `loan_duration_months` | Repayment Tenure | Integer | Supported values | `6`, `12`, `18`, `24`, `36` Months |
| 6 | `credit_score` | CIBIL / Credit Score | Integer | 300 to 850 | Numerical |
| 7 | `existing_loans` | Active Loans with Other MFIs | Integer | ≥ 0 | Numerical |
| 8 | `previous_defaults` | Past Default Count | Integer | ≥ 0 | Numerical |
| 9 | `recent_applications` | Inquiries (Past 90 Days) | Integer | ≥ 0 | Numerical |
| 10 | `repayment_history` | Repayment Track Record | String | Required | `Excellent`, `Good`, `Fair`, `Poor`, `Critical` |

---

## 7. Risk Tier Display & Neutral Phrasing

The application avoids accusatory or defamatory language. Output from the automated evaluation is classified into 3 borrower-friendly tiers:

- **LOW RISK**:
  - Badge: Emerald (`badge-low-risk`)
  - Description: *"Your application currently shows a lower estimated fraud risk."*
- **MEDIUM RISK**:
  - Badge: Amber (`badge-medium-risk`)
  - Description: *"Your application may require additional review."*
- **HIGH RISK**:
  - Badge: Rose (`badge-high-risk`)
  - Description: *"Your application has been flagged for additional review."*

When evaluation results have not yet been produced, the UI displays:
- *"Automated risk evaluation pending. Machine learning risk scoring will be integrated in Phase 7."*

---

## 8. Phase 7 Backend Dependencies

Because Phase 6 is focused exclusively on the borrower frontend, backend endpoints for loan persistence and ML pipeline orchestration currently remain in scaffolding:

1. **`POST /api/loans/`**:
   - **Current Backend Status**: Scaffolding returning `{"message": "Loan creation endpoint initialized (Phase 7)"}`.
   - **Phase 7 Requirement**: Persist `LoanApplication` into PostgreSQL `loan_applications` table, bind to `current_user.id`, invoke ML pipeline (`ml/predict.py`), persist `FraudPrediction` record, and return `LoanApplicationResponse`.
2. **`GET /api/loans/`**:
   - **Current Backend Status**: Scaffolding returning `{"message": "Loan list endpoint initialized (Phase 7)"}`.
   - **Phase 7 Requirement**: Query all loans owned by `current_user.id` from PostgreSQL and return a list of `LoanApplicationResponse`.
3. **`GET /api/loans/{id}`**:
   - **Current Backend Status**: Scaffolding returning `{"message": "Get loan {loan_id} initialized (Phase 7)"}`.
   - **Phase 7 Requirement**: Query specific loan by ID, verify borrower ownership, and return full loan profile with nested `fraud_prediction`.
4. **`GET /api/fraud/{loan_id}`**:
   - **Current Backend Status**: Scaffolding returning `{"message": "Fraud prediction details for loan {loan_id} initialized (Phase 8)"}`.
   - **Phase 7 Requirement**: Return `FraudPredictionResponse` for the given loan application.

---

## 9. How to Run the Frontend

### Prerequisites
- Node.js v18+ and npm installed.
- FastAPI backend server running on `http://localhost:8000`.

### Development Server
```powershell
cd frontend
npm run dev
```
Access the application at **`http://localhost:5173`**.

### Production Build
```powershell
cd frontend
npm run build
```
Builds static assets into `frontend/dist/`.
