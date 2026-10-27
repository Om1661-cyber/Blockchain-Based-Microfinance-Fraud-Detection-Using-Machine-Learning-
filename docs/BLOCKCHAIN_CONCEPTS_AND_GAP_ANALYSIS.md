# Blockchain Concepts Audit and Implementation Update

## Executive summary

The project already had a substantial blockchain audit implementation. The main missing requested feature was a real wallet-to-user linking workflow. This update adds MetaMask connection and ownership proof without replacing the existing backend-signed audit transaction model.

## Concepts already implemented in the supplied project

| Concept | Existing implementation | Status / caveat |
|---|---|---|
| Ethereum-compatible EVM | Anvil RPC configured at `http://127.0.0.1:8545` | Local development chain, not a public production network |
| Solidity smart contract | `blockchain/contracts/MicrofinanceLoanRegistry.sol` | Implemented |
| Contract owner and access control | `owner`, `onlyOwner`, `authorizedRecorders`, `onlyAuthorized` | Implemented; contract owner must authorize the backend recorder address before recording if it differs from deployer |
| On-chain data structures | `LoanRecord` struct and `mapping(uint256 => LoanRecord)` | Implemented |
| Transaction validation | Duplicate loan prevention, nonzero hash, risk tier range checks | Implemented |
| Events | `LoanRegistered`, `RecorderAuthorized` | Implemented |
| Cryptographic hashing | Deterministic canonical application representation and SHA-256 | Implemented; canonicalization must remain stable across versions |
| Tamper-evident integrity checking | `verifyLoan` and `/api/blockchain/verify/{loan_id}` | Implemented; a mismatch may also result from legitimate off-chain fields changing after the anchor |
| Transaction signing | Web3.py signs backend recorder transactions | Implemented; this is a backend service account, not the borrower wallet |
| Transaction receipt and metadata | Hash, block number, gas use, contract address saved in PostgreSQL | Implemented |
| On-chain record retrieval | `getLoan`, `/api/blockchain/{loan_id}` | Implemented |
| Duplicate prevention in API | Checks existing transaction metadata before registering | Implemented, though DB and chain can diverge after partial failures |
| ML risk classification | ML output mapped to LOW/MEDIUM/HIGH and anchored on-chain | Implemented for manual admin-triggered anchoring |
| Wallet connection | No original MetaMask integration found | Added by this update |
| Wallet ownership proof | No original signature challenge found | Added by this update using a one-time, five-minute EIP-191 message |
| Wallet/user association | No wallet address field found in original user model | Added with unique address and Alembic migration |

## Updates made in this version

1. Added `wallet_address`, `wallet_challenge_message`, and `wallet_challenge_expires_at` to the `users` model.
2. Added Alembic migration `backend/alembic/versions/7d3a9b1c2e40_add_wallet_linking_fields.py`.
3. Added authenticated endpoints:
   - `POST /api/wallet/challenge`
   - `POST /api/wallet/link`
4. Added server-side signature recovery using `eth-account`. The backend checks challenge equality, expiration, recovered signer, and whether the address is already linked to another user. The challenge is cleared after success.
5. Added `WalletConnect.jsx` to the React navigation bar. It connects MetaMask, checks the expected chain ID, asks the user to sign a message, and calls the wallet-link API.
6. Added `wallet_address` to safe user profile and login/register responses.
7. Added wallet integration notes to `docs/blockchain.md` and `README.md`.
8. Tightened backend signing-key fallback: the built-in Anvil test key is permitted only when DEBUG is enabled and the RPC is localhost/127.0.0.1 with chain ID 31337. A configured `BLOCKCHAIN_CHAIN_ID` mismatch now stops transaction submission.

## Concepts now built after this update

- Wallet connection through MetaMask provider.
- EVM network/chain ID checking in the wallet UI.
- Wallet address retrieval and checksum normalization.
- EIP-191 `personal_sign` wallet ownership proof.
- Random one-time challenge and five-minute expiry.
- Server-side signature recovery and signer/address matching.
- Unique wallet-to-application-user association.
- Replay prevention by clearing the challenge after successful linking.
- Wallet-link audit event in the application database.
- Existing smart contract authorization, immutable first-write loan anchor, transaction receipt, events, hashes, and verification remain in place.

## Important distinction: wallet linking is not borrower-signed loan registration

The new MetaMask feature proves that the logged-in user controls the linked address. It does **not** make the borrower the sender of the current `registerLoan` transaction. Existing loan anchoring remains signed by the backend recorder account through Web3.py. This separation is deliberate: it avoids placing private keys in the browser and keeps backend-controlled recording permissions. If a project rubric specifically requires each borrower to sign the actual loan-registration transaction, the transaction architecture and contract authorization flow would need another change.

## Existing limitations / follow-up recommendations

1. **Anchoring is manual:** the existing UI exposes an administrator action to anchor an application. Loan submission and ML prediction do not automatically write to the blockchain. For a demonstrable workflow, anchor a loan from the Application Details page and then verify it.
2. **Owner authorization:** after deployment, call `setAuthorizedRecorder(backend_signer_address, true)` from the contract owner if the backend signer is not already authorized. The backend cannot call this function unless it is the owner.
3. **Privacy:** full borrower PII and financial fields stay in PostgreSQL. Only the hash, categorical risk tier, timestamp and recorder address are on-chain. A hash is not encryption; avoid low-entropy raw values or personal data in events.
4. **Post-anchor edits:** the current hash includes loan features and prediction metadata. If those values legitimately change after anchoring, verification will report a mismatch. Treat this as a new version/event or re-anchor under a versioned record design rather than overwriting the immutable record.
5. **Transaction/database atomicity:** blockchain transactions and PostgreSQL commits cannot share a single ACID transaction. A transaction can be mined while saving its metadata fails. Production hardening should reconcile on-chain records with DB records.
6. **Development secrets:** the provided ZIP included `backend/.env`. The updated ZIP omits local `.env` files. Use `.env.example` to create your own local config. Rotate any non-test secrets that were included in the shared ZIP.
7. **Testing environment:** the source compiles syntactically, but full backend and frontend test suites were not executed in this analysis environment because Web3/eth-account dependencies and frontend `node_modules` were not installed here. Install project requirements and run the checks below on your machine.

## Run and verify the update

### Backend

From `backend/`:

```bash
# activate your existing virtual environment first
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Open `http://localhost:8000/docs`, log in through `/api/auth/login`, click **Authorize**, and use the returned bearer token. Test `POST /api/wallet/challenge`, then sign its message from MetaMask through the frontend; do not manually fabricate a signature.

### Frontend

From `frontend/`:

```bash
npm install
npm run dev
```

Set `VITE_API_BASE_URL=http://localhost:8000` and `VITE_BLOCKCHAIN_CHAIN_ID=31337` in `frontend/.env`. Configure MetaMask with RPC `http://127.0.0.1:8545` and chain ID `31337`, then log in and click **Connect wallet**.

### Blockchain audit demonstration

1. Start Anvil.
2. Deploy `MicrofinanceLoanRegistry.sol` to that same Anvil instance.
3. Configure `BLOCKCHAIN_CONTRACT_ADDRESS`, `BLOCKCHAIN_RPC_URL`, and `BLOCKCHAIN_CHAIN_ID=31337` in `backend/.env`.
4. Ensure the configured backend signing account is authorized by the contract owner.
5. Submit a loan and wait for the ML result.
6. As an administrator, open that application and choose **Anchor to Blockchain**.
7. Inspect the transaction hash and block number.
8. Run **Verify on Blockchain**. Expect a match if the anchored fields have not changed.
9. For a tamper demo, alter a hashed off-chain field in a test database and run verification again; it should report a mismatch. Restore test data afterwards.

## Validation performed in this update

- Python syntax compilation passed for `backend/app` and Alembic migration files.
- Both bundled contract ABIs contain the expected existing contract functions.
- Full API tests and React production build were not run because the current analysis runtime does not have the project's `web3`/`eth-account` Python packages or frontend `node_modules` installed.
