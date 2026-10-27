# Phase 5: Authentication and Authorization Documentation

## 1. Authentication Architecture

The authentication and authorization subsystem provides secure identity management, access control, and auditing for the **Blockchain-Based Microfinance Fraud Detection** application.

### Key Architectural Principles
- **Stateless Authentication**: Relies on cryptographically signed JSON Web Tokens (JWT) adhering to RFC 7519, minimizing database lookups for session validation.
- **Bcrypt Password Security**: Passwords are never stored in plaintext or logged; one-way salted hashes are computed using direct `bcrypt` bindings.
- **Role-Based Access Control (RBAC)**: Enforces strict separation of responsibilities between `BORROWER` and `ADMIN` roles using FastAPI dependency injection (`require_role`).
- **Audit Traceability**: Key identity lifecycle events (`USER_REGISTERED`, `LOGIN_SUCCESS`, `LOGIN_FAILED`) are persistently recorded in the PostgreSQL `audit_logs` table.
- **Zero Exposure**: Hashes, passwords, or internal database metadata are never exposed through API schemas or logs.

```
       +--------------------+
       |   Client Request   |
       +---------+----------+
                 |
                 v
   +----------------------------+
   | FastAPI OAuth2 Bearer Auth |
   +-------------+--------------+
                 |
                 v
    +--------------------------+
    | PyJWT Signature & Expiry |
    +------------+-------------+
                 |
                 v
    +--------------------------+
    | PostgreSQL User Lookup   |
    +------------+-------------+
                 |
                 v
    +--------------------------+
    | Role-Based Authorization |
    |    (BORROWER / ADMIN)    |
    +------------+-------------+
                 |
                 v
    +--------------------------+
    | Endpoint / Controller    |
    +--------------------------+
```

---

## 2. Registration Flow

The registration endpoint allows new users to create accounts:
- **Endpoint**: `POST /api/auth/register`
- **Default Role**: All public registrations automatically assign the `BORROWER` role. Public callers are strictly prohibited from creating `ADMIN` accounts.
- **Input Validation**:
  - `name`: Required string, 2 to 100 characters.
  - `email`: Normalized lowercase, validated via RFC-compliant email validation (`EmailStr`).
  - `password`: Enforces a minimum length of 8 characters and a maximum length of 72 characters (the bcrypt password truncation limit).
- **Duplicate Prevention**: If an account with the specified email already exists, the API returns `400 Bad Request` with message `"Email already registered"`.
- **Flow**:
  1. Validate incoming JSON payload against `UserRegisterRequest`.
  2. Normalize email: `user_in.email.strip().lower()`.
  3. Verify email uniqueness against `users` table.
  4. Generate salted bcrypt hash: `hash_password(user_in.password)`.
  5. Insert user record into `users` with `role = "BORROWER"`.
  6. Emit `USER_REGISTERED` entry into `audit_logs`.
  7. Generate JWT access token and return `TokenResponse`.

---

## 3. Password Hashing

- **Algorithm**: `bcrypt` (Blowfish-based adaptive hashing algorithm).
- **Salt Generation**: Bcrypt automatically generates a unique 128-bit cryptographic salt per password, preventing rainbow table attacks.
- **Cost Factor**: Configured to work factor 12 (`rounds=12`), providing strong resistance against brute-force attacks while remaining efficient for web requests.
- **Verification**: `bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))` compares against timing attacks.
- **Safety**:
  - Plaintext passwords exist only in memory during the execution of registration/authentication and are never written to disk, databases, or logs.
  - Pydantic response models (`UserProfileResponse`, `TokenResponse`) explicitly omit `password_hash`.

---

## 4. Login Flow

- **Endpoint**: `POST /api/auth/login`
- **Payload**: `email` and `password`.
- **Timing-Safe Credential Verification**:
  1. Retrieve user by normalized email (`email.strip().lower()`).
  2. If user does not exist, run a dummy bcrypt check against a constant hash to mitigate user enumeration timing attacks, record a `LOGIN_FAILED` audit entry with `user_id = NULL`, and return `401 Unauthorized`.
  3. If user exists, verify provided password against `user.password_hash`.
  4. If verification fails, record a `LOGIN_FAILED` audit entry with `user_id = user.id` and return `401 Unauthorized`.
  5. Both failure cases return the uniform error message: `"Invalid email or password"`.
  6. If verification succeeds, create an audit record `LOGIN_SUCCESS`, mint a signed JWT access token, and return `TokenResponse`.

---

## 5. JWT (JSON Web Tokens)

Authentication tokens are constructed and parsed using `PyJWT`:
- **Header**: Contains token type (`typ: "JWT"`) and signing algorithm (`alg: "HS256"`).
- **Signature**: Generated via HMAC-SHA256 using `SECRET_KEY` loaded from environment settings.
- **Transport**: Standard HTTP `Authorization: Bearer <token>` header.

---

## 6. JWT Claims

Tokens contain strictly necessary claims to maintain low overhead and avoid data leakage:

| Claim | Key | Type | Description |
|---|---|---|---|
| Subject | `sub` | `str` | String-formatted user identifier (e.g. `"1"`) |
| Role | `role` | `str` | User access role (`BORROWER` or `ADMIN`) |
| Issued At | `iat` | `int` | Unix timestamp of token issuance |
| Expiration | `exp` | `int` | Unix timestamp of token expiration |

> [!IMPORTANT]
> The JWT token **never** contains passwords, password hashes, credit scores, account balances, or any sensitive financial parameters.

---

## 7. Token Expiration

- **Setting**: `ACCESS_TOKEN_EXPIRE_MINUTES` in `.env` (defaults to 1440 minutes = 24 hours).
- **Enforcement**:
  - `exp` is calculated at creation: `datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)`.
  - During token decoding, PyJWT automatically validates `exp`. If the timestamp is in the past, an `ExpiredSignatureError` is raised, returning `401 Unauthorized` with `Token has expired`.

---

## 8. Current-User Authentication

The `get_current_user` FastAPI dependency extracts and authenticates the requesting user:

```python
async def get_current_user(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
) -> User:
    # 1. Decodes JWT token
    # 2. Validates HMAC signature and expiration
    # 3. Extracts user ID from 'sub' claim
    # 4. Loads User from PostgreSQL
    # 5. Raises 401 if missing, invalid, or expired
    ...
```

Protected endpoints declare `current_user: User = Depends(get_current_user)` to guarantee that only authenticated users can access the endpoint.

---

## 9. Role-Based Authorization (RBAC)

Authorization is implemented as a parameterized dependency factory:

```python
def require_role(*allowed_roles: str):
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP403_FORBIDDEN,
                detail=f"Access denied: Requires one of {list(allowed_roles)} privileges"
            )
        return current_user
    return role_checker
```

### Usage Examples
- Admin-only endpoints: `Depends(require_role("ADMIN"))`
- Borrower or Admin endpoints: `Depends(require_role("BORROWER", "ADMIN"))`

---

## 10. BORROWER Role

- Assigned automatically to all publicly registered users.
- Permissions:
  - Submit loan applications (Phase 6).
  - View borrower's own loan applications and fraud assessment status.
  - Cannot access administrative metrics, system configuration, or admin-only review routes.

---

## 11. ADMIN Role

- Permissions:
  - Access all administrative endpoints and system metrics.
  - Review all loans across all borrowers.
  - Inspect audit logs and fraud risk predictions.
- **Security Boundary**: Public registration cannot grant `ADMIN` role. Administrators must be provisioned via the secure offline CLI tool `backend/create_admin.py`.

---

## 12. Audit Logging

Every identity lifecycle event is permanently recorded in the PostgreSQL `audit_logs` table via `auth_service.create_audit_record()`:

| Action | Target User ID | Description Details |
|---|---|---|
| `USER_REGISTERED` | User ID | User registered: `<email>` with role: `<role>` |
| `LOGIN_SUCCESS` | User ID | Successful login for email: `<email>` |
| `LOGIN_FAILED` | User ID / NULL | Failed login attempt for email: `<email>` (Invalid password / Unknown user) |

- **Security Compliance**: Audit descriptions contain only action metadata and email identifiers. Passwords, hashes, and JWT tokens are **strictly excluded**.

---

## 13. Security Considerations

1. **Password Salt & Work Factor**: Bcrypt work factor 12 provides exponential protection against hardware-accelerated dictionary attacks.
2. **Length Limit**: Bcrypt has an inherent 72-byte password length truncation limit. The schema enforces `max_length=72` to avoid truncation illusions.
3. **Timing Attack Protection**: Dummy bcrypt comparison executes on non-existent email logins, equalizing response latency between invalid passwords and unknown accounts.
4. **Secret Key Length**: `SECRET_KEY` conforms to RFC 7518 minimum 256-bit (32 bytes) requirement for HS256 signatures.
5. **Separation of Concerns**: Machine learning pipelines (`ml/`) and database models (`backend/app/models/`) are isolated from authentication dependencies.

---

## 14. How to Run Authentication

### Prerequisites
- PostgreSQL 18 running on port 5432 with database `microfinance_fraud`.
- Python 3.13 virtual or system environment with required packages (`fastapi`, `bcrypt`, `pyjwt`, `pydantic`, `sqlalchemy`, `psycopg2-binary`).

### Launch API Server
```powershell
cd backend
py -3.13 -m uvicorn app.main:app --reload --port 8000
```

The API documentation will be available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

---

## 15. How to Create Development Admin

Administrators cannot be created through the public API. Use the controlled management CLI script:

### Interactive Mode
```powershell
cd backend
py -3.13 create_admin.py
```
Prompts:
1. Full Name: `System Administrator`
2. Email Address: `admin@example.com`
3. Password (securely masked via `getpass`): `********`
4. Confirm Password: `********`

### Non-Interactive / Scripted Mode
```powershell
cd backend
py -3.13 create_admin.py --name "System Admin" --email "admin@example.com" --password "AdminSecurePassword123"
```

The script will:
- Validate input fields (minimum 8 characters password).
- Verify email uniqueness.
- Hash password with bcrypt.
- Assign `ADMIN` role.
- Insert record into `users` and record `USER_REGISTERED` in `audit_logs`.

---

## 16. API Examples

### 1. Register a Borrower Account
**Request**:
```http
POST /api/auth/register HTTP/1.1
Host: localhost:8000
Content-Type: application/json

{
  "name": "Jane Borrower",
  "email": "jane@example.com",
  "password": "SecurePassword123"
}
```

**Response (`201 Created`)**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": 2,
    "name": "Jane Borrower",
    "email": "jane@example.com",
    "role": "BORROWER",
    "created_at": "2026-09-18T10:15:00Z"
  }
}
```

### 2. Login
**Request**:
```http
POST /api/auth/login HTTP/1.1
Host: localhost:8000
Content-Type: application/json

{
  "email": "jane@example.com",
  "password": "SecurePassword123"
}
```

**Response (`200 OK`)**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": 2,
    "name": "Jane Borrower",
    "email": "jane@example.com",
    "role": "BORROWER",
    "created_at": "2026-09-18T10:15:00Z"
  }
}
```

### 3. Get Current User Profile (`/me`)
**Request**:
```http
GET /api/auth/me HTTP/1.1
Host: localhost:8000
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

**Response (`200 OK`)**:
```json
{
  "id": 2,
  "name": "Jane Borrower",
  "email": "jane@example.com",
  "role": "BORROWER",
  "created_at": "2026-09-18T10:15:00Z"
}
```

### 4. Admin Role Check (Forbidden for Borrower)
**Request**:
```http
GET /api/auth/admin-check HTTP/1.1
Host: localhost:8000
Authorization: Bearer <BORROWER_JWT_TOKEN>
```

**Response (`403 Forbidden`)**:
```json
{
  "detail": "Access denied: Requires one of ['ADMIN'] privileges"
}
```

---

## 17. Automated Testing

The complete test suite is located at `backend/tests/test_auth.py`.

### Run Tests
```powershell
py -3.13 backend/tests/test_auth.py
```

### Test Coverage (16 Test Cases)
1. **TEST 1**: Successful Registration (`POST /api/auth/register` returns 201 and valid JWT)
2. **TEST 2**: Duplicate Email Rejection (returns 400 Bad Request)
3. **TEST 3**: Invalid Registration Data (validates email format, short password, missing name)
4. **TEST 4**: Successful Login (`POST /api/auth/login` returns 200 and valid JWT)
5. **TEST 5**: Wrong Password Rejection (returns 401 Unauthorized)
6. **TEST 6**: Non-Existent Email Rejection (returns 401 Unauthorized with timing protection)
7. **TEST 7**: Missing JWT Rejection (`GET /api/auth/me` without Authorization header returns 401)
8. **TEST 8**: Invalid/Forged JWT Rejection (`GET /api/auth/me` with tampered token returns 401)
9. **TEST 9**: Expired JWT Rejection (`GET /api/auth/me` with expired token returns 401)
10. **TEST 10**: Profile Retrieval (`GET /api/auth/me` returns current user record matching token)
11. **TEST 11**: BORROWER Role Default (verifies user registered via API has role `"BORROWER"`)
12. **TEST 12**: ADMIN Role Provisioning (verifies user created with `ADMIN` role is recognized)
13. **TEST 13**: BORROWER Denied ADMIN-Only Access (BORROWER token gets HTTP 403 on ADMIN endpoint)
14. **TEST 14**: Bcrypt Password Storage (verifies password stored starts with `$2b$` and != plaintext)
15. **TEST 15**: Password Hash Omission (verifies `password_hash` is not in registration, login, or `/me` responses)
16. **TEST 16**: Audit Logging (verifies `USER_REGISTERED`, `LOGIN_SUCCESS`, `LOGIN_FAILED` entries in `audit_logs`)
