# Phase 7: Blockchain Integration & Smart Contract Documentation

## 1. Why Blockchain is Used

In microfinance and peer lending platforms, borrowers, credit officers, and auditors require trust and accountability. If loan application records, risk scores, or credit decisions were stored exclusively in a standard relational database (like PostgreSQL), any database administrator or compromised privileged account could covertly alter records—for instance, changing an approved loan amount, retroactively modifying credit defaults, or suppressing a high-risk fraud flag.

By integrating an Ethereum-compatible blockchain as a **tamper-evident audit layer**, the platform anchors a cryptographic fingerprint (SHA-256 hash) of each loan record onto an immutable distributed ledger. Any retroactive database tampering immediately creates a hash mismatch between the off-chain PostgreSQL data and the on-chain blockchain record.

> **Key Architectural Principle:**  
> *"Machine learning performs fraud-risk analysis, while blockchain provides a tamper-evident audit trail for important loan application and decision records."*

---

## 2. What Blockchain Solves vs What it Does NOT Solve

### What Blockchain Solves:
1. **Tamper-Evident Immutability**: Once an audit hash is recorded on-chain, it cannot be deleted, altered, or overwritten.
2. **Transparent Timestamping & Attestation**: Proves cryptographically that a specific loan application and decision state existed at a precise block number and timestamp.
3. **Independent Verification**: Anyone with access to the off-chain data can independently recompute the canonical SHA-256 hash and verify it against the public smart contract without trusting the backend database.
4. **Accountability**: Each record captures the authorized Ethereum address that submitted the transaction (`recordedBy`).

### What Blockchain Does NOT Solve:
1. **Blockchain Does NOT Detect Fraud**: The Machine Learning model performs fraud detection. Blockchain only stores proof of the model's output.
2. **Blockchain Does NOT Validate Data Truthfulness**: If a borrower submits false salary details, the blockchain only records that those specific details were submitted; it cannot verify if the borrower lied in real life (the "Garbage In, Garbage Out" reality of oracles).
3. **Blockchain Does NOT Replace PostgreSQL**: PostgreSQL stores full relational borrower data, querying indices, and historical transactions. Blockchain stores only cryptographic reference hashes.
4. **Blockchain Does NOT Make ML Predictions Correct**: The model's accuracy depends on its training and evaluation, not the blockchain.

---

## 3. Off-Chain vs On-Chain Data Privacy

To strictly comply with data protection principles and prevent public leakage of personally identifiable information (PII), **no sensitive data is stored on-chain**.

| Data Attribute | Storage Location | Privacy & Exposure Rationale |
|---|---|---|
| Borrower Name, Email, Password Hash | **PostgreSQL (Off-Chain)** | Private PII; strictly forbidden on public/shared ledgers. |
| Monthly Income, Loan Amount | **PostgreSQL (Off-Chain)** | Sensitive financial data kept confidential. |
| Credit Score, Existing Debt, Defaults | **PostgreSQL (Off-Chain)** | Sensitive credit bureau information. |
| Exact ML Features & Probabilities | **PostgreSQL (Off-Chain)** | Proprietary algorithmic features. |
| **`loanId`** (uint256) | **Blockchain (On-Chain)** | Public reference index linking to the off-chain record. |
| **`applicationHash`** (bytes32) | **Blockchain (On-Chain)** | One-way 32-byte SHA-256 hash. Mathematically impossible to reverse engineer into raw data. |
| **`riskLevel`** (uint8) | **Blockchain (On-Chain)** | High-level categorical classification (`0=LOW`, `1=MEDIUM`, `2=HIGH`). |
| **`timestamp`** (uint256) | **Blockchain (On-Chain)** | Block timestamp anchoring when the transaction was sealed. |
| **`recordedBy`** (address) | **Blockchain (On-Chain)** | Ethereum account of the authorized backend recorder. |

---

## 4. Architecture Diagram

```
[Borrower / React UI]
         │
         │  1. Submit Loan Application (₹)
         ▼
[FastAPI Backend] ──────► [PostgreSQL Database] (Stores full PII & Financial Record)
         │
         │  2. Execute Preprocessing & Inference
         ▼
[ML Inference Model] ───► [Probability & Risk Tier] (LOW / MEDIUM / HIGH)
         │
         │  3. Generate Deterministic Canonical SHA-256 Hash
         ▼
[Canonical Application Hash] (0x...)
         │
         │  4. Submit registerLoan(loanId, hash, riskLevel) via Web3.py
         ▼
[Anvil Local EVM RPC: http://127.0.0.1:8545]
         │
         │  5. Mines Transaction & Emits LoanRegistered Event
         ▼
[MicrofinanceLoanRegistry Smart Contract] (Address: 0x5FbDB2315678afecb367f032d93F642f64180aa3)
         │
         │  6. Return Transaction Hash & Block Number
         ▼
[PostgreSQL: blockchain_transactions] (Stores Audit Proof Metadata)
         │
         │  7. Query & Cross-Verify On-Chain
         ▼
[React UI: Application Details Page] ("Verified: Integrity Intact" / "Tamper Detected")
```

---

## 5. Smart Contract Architecture (`MicrofinanceLoanRegistry.sol`)

Contract Location: [`blockchain/contracts/MicrofinanceLoanRegistry.sol`](file:///c:/Users/omson/Downloads/Projects/MicroFinance_fraud/blockchain/contracts/MicrofinanceLoanRegistry.sol)

### Data Structures:
```solidity
struct LoanRecord {
    uint256 loanId;
    bytes32 applicationHash; // 32-byte deterministic SHA-256 hash
    uint8 riskLevel;        // 0 = LOW, 1 = MEDIUM, 2 = HIGH
    uint256 timestamp;      // Block timestamp
    address recordedBy;     // Recorder address
    bool exists;            // Immutability guard flag
}
```

### Access Control:
- **`owner`**: The contract deployer. Can grant or revoke recording permissions via `setAuthorizedRecorder(address, bool)`.
- **`authorizedRecorders`**: Mapping of authorized backend accounts permitted to call `registerLoan`.
- Borrowers and unauthenticated callers are strictly barred from recording or modifying on-chain records.

### Functions:
1. `registerLoan(uint256 loanId, bytes32 applicationHash, uint8 riskLevel) external onlyAuthorized`:
   - Enforces `!loans[loanId].exists` (Immutability requirement: records cannot be overwritten).
   - Validates `applicationHash != bytes32(0)` and `riskLevel <= 2`.
   - Records block timestamp and sender address.
   - Emits `LoanRegistered` event.
2. `getLoan(uint256 loanId) external view returns (uint256, bytes32, uint8, uint256, address, bool)`:
   - Returns the complete immutable audit record for public inspection.
3. `verifyLoan(uint256 loanId, bytes32 applicationHash) external view returns (bool)`:
   - Returns `true` if the supplied hash matches the on-chain anchor exactly; `false` otherwise.
4. `loanExists(uint256 loanId) external view returns (bool)`:
   - Returns whether a given loan ID has already been anchored.

### Events:
- `event LoanRegistered(uint256 indexed loanId, bytes32 applicationHash, uint8 riskLevel, uint256 timestamp, address recordedBy)`
- `event RecorderAuthorized(address indexed recorder, bool status)`

---

## 6. Deterministic Canonical Hashing Specification

To ensure that the cryptographic hash is 100% reproducible, the backend builds a normalized canonical string before hashing:

### Exact Canonical Format:
```text
loan_id:{id}|amount:{amount:.2f}|duration:{duration}|income:{income:.2f}|employment:{employment}|existing_loans:{existing_loans}|defaults:{defaults}|credit_score:{credit_score}|recent_apps:{recent_apps}|repayment:{repayment}|prob:{probability:.4f}|risk:{risk_level}|version:{model_version}
```

### Canonicalization Rules:
1. **Field Ordering**: Strictly invariant order as defined above.
2. **Numeric Precision**:
   - `amount` and `income`: Formatted to exactly 2 decimal places (e.g. `50000.00`).
   - `duration`, `existing_loans`, `defaults`, `credit_score`, `recent_apps`: Formatted as integers.
   - `probability`: Formatted to exactly 4 decimal places (e.g. `0.1520`).
3. **Strings**: Whitespace stripped, standard casing preserved (`Salaried`, `Self-Employed`, `LOW`, etc.).
4. **Hashing Algorithm**: SHA-256 computed on UTF-8 bytes.
5. **Output Format**: `0x` + 64 hex characters (32 bytes).

---

## 7. Web3.py Backend Blockchain Service

Location: [`backend/app/services/blockchain_service.py`](file:///c:/Users/omson/Downloads/Projects/MicroFinance_fraud/backend/app/services/blockchain_service.py)

Key capabilities:
- **Connection Management**: Connects to `http://127.0.0.1:8545` via `Web3.HTTPProvider`.
- **ABI & Contract Binding**: Loads compiled JSON ABI from `backend/app/blockchain/abi/MicrofinanceLoanRegistry.json` and initializes contract instance.
- **Signing & Nonce Tracking**: Fetches transaction nonce from Anvil, estimates gas, signs transaction using `BLOCKCHAIN_PRIVATE_KEY` (or Anvil dev account), and broadcasts raw transaction.
- **Receipt Processing**: Waits for transaction confirmation receipt, extracts block number, gas used, and transaction hash.
- **PostgreSQL Persistence**: Saves transaction metadata in `blockchain_transactions` table.

---

## 8. Anvil Local EVM & Remix IDE Setup

### Anvil Environment Details
- **RPC URL**: `http://127.0.0.1:8545`
- **Chain ID**: `31337`
- **Default Test Account #0**: `0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266`
- **Default Test Private Key #0**: `0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80`

### Manual Deployment via Remix IDE:
1. Open **[Remix IDE](https://remix.ethereum.org)** in your web browser.
2. Create a new file: `MicrofinanceLoanRegistry.sol` and paste the code from `blockchain/contracts/MicrofinanceLoanRegistry.sol`.
3. In the **Solidity Compiler** tab:
   - Select compiler version: `0.8.20` or higher.
   - Click **Compile MicrofinanceLoanRegistry.sol**.
4. In the **Deploy & Run Transactions** tab:
   - In the **ENVIRONMENT** dropdown, select: **Custom - External Http Provider**.
   - Enter RPC URL: `http://127.0.0.1:8545`.
   - Remix will connect and display network ID `31337` with Account `0xf39Fd... (10000 ETH)`.
   - Select contract `MicrofinanceLoanRegistry`.
   - Click **Deploy**.
5. Once deployed:
   - Copy the deployed contract address (typically `0x5FbDB2315678afecb367f032d93F642f64180aa3`).
   - Paste into `backend/.env`:
     ```env
     BLOCKCHAIN_CONTRACT_ADDRESS="0x5FbDB2315678afecb367f032d93F642f64180aa3"
     ```

---

## 9. Environment Variables

In `backend/.env`:
```env
BLOCKCHAIN_RPC_URL="http://127.0.0.1:8545"
BLOCKCHAIN_CONTRACT_ADDRESS="0x5FbDB2315678afecb367f032d93F642f64180aa3"
BLOCKCHAIN_PRIVATE_KEY="0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
BLOCKCHAIN_CHAIN_ID=31337
```

---

## 10. REST API Endpoints

### 1. `GET /api/blockchain/status`
Returns connection status to Anvil, chain ID, and contract address.

### 2. `POST /api/blockchain/register/{loan_id}`
- **Access**: Restricted to `ADMIN`.
- Fetches loan from PostgreSQL.
- Generates canonical SHA-256 hash.
- Calls `registerLoan` on Anvil.
- Saves transaction metadata in `blockchain_transactions`.
- Returns `BlockchainTransactionResponse`.

### 3. `GET /api/blockchain/{loan_id}`
- **Access**: Loan owner (Borrower) or `ADMIN`.
- Returns stored blockchain metadata for the loan.

### 4. `GET /api/blockchain/verify/{loan_id}`
- **Access**: Loan owner (Borrower) or `ADMIN`.
- Recomputes SHA-256 hash from PostgreSQL database.
- Queries smart contract `getLoan(loan_id)` and `verifyLoan(loan_id, hash)`.
- Compares hashes:
  - If equal: returns `verified: true` with success message.
  - If mismatch: returns `verified: false` with tamper detection alert.

---

## 11. Verification Testing

Run automated tests via pytest:
```powershell
py -3.13 -m pytest backend/tests/test_blockchain.py -v
```
All 14 tests execute against the live Anvil node and PostgreSQL database:
- Deterministic canonical hashing
- Hash sensitivity to feature modification
- ABI schema completeness
- Anvil node connectivity & chain ID verification
- Real transaction signing & receipt validation
- Immutability duplicate rejection
- PostgreSQL metadata persistence
- On-chain record retrieval
- Matching hash verification
- Tamper detection (simulated database mutation)
- Role-based authorization (Admin only for registration)
- Error handling on unconfigured contract / offline RPC


## 12. MetaMask Wallet Linking (Added)

The frontend now provides a Connect Wallet control for authenticated users. It expects the configured local Anvil network (default chain ID `31337`) and uses an EIP-191 `personal_sign` challenge to prove control of the selected address. The backend issues a random, short-lived, one-time challenge tied to the authenticated user, verifies the signature with `eth-account`, rejects an address already linked to another account, and stores only the checksummed wallet address in the user record. Challenge fields are cleared after successful linking.

Endpoints (JWT required):
- `POST /api/wallet/challenge` — issue a five-minute one-time challenge.
- `POST /api/wallet/link` — verify `{ "address": "0x...", "message": "...", "signature": "0x..." }` and link the address.
- `GET /api/auth/me` — returns `wallet_address` when linked.

Database migration: `7d3a9b1c2e40_add_wallet_linking_fields.py`. Run `alembic upgrade head` from the backend directory.

**Architecture note:** Wallet linking proves control of the address; it does not replace application login or automatically make the borrower the smart-contract transaction signer. The current blockchain service still submits audit-anchor transactions using its configured backend recorder account. Keep those roles separate unless the contract and transaction workflow are intentionally redesigned.

**Local setup:** Add `VITE_BLOCKCHAIN_CHAIN_ID=31337` to `frontend/.env` if you want to override the default. Add Anvil's RPC (`http://127.0.0.1:8545`, chain ID `31337`) to MetaMask. Never use Anvil's publicly known development keys for real funds.
