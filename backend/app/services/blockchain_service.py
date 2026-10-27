"""
Production Blockchain Integration Service (Web3.py + EIP-712 + Outbox Pattern)
================================================================================
Manages EVM connectivity, smart contract interactions, EIP-712 oracle score signing,
borrower consent verification, cross-institution identity checks, serialized nonce
handling, and EIP-1559 gas fee strategies.

STRICT PRIVACY ENFORCEMENT:
Zero personal data is ever transmitted on-chain. Identities are hashed using server-salted
HMAC-SHA256 digests (`identityHash`).
"""

import json
from datetime import datetime, timezone
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Tuple
from eth_account import Account
from eth_account.messages import encode_typed_data
from hexbytes import HexBytes
from sqlalchemy.orm import Session
from web3 import Web3
from web3.exceptions import ContractLogicError, Web3Exception

from app.core.config import settings
from app.core.key_provider import get_key_provider
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus

# Path to compiled MicrofinanceLoanRegistry ABI
ABI_PATH = Path(__file__).resolve().parent.parent / "blockchain" / "abi" / "MicrofinanceLoanRegistry.json"
FALLBACK_ABI_PATH = Path(__file__).resolve().parent.parent.parent.parent / "blockchain" / "ABI" / "MicrofinanceLoanRegistry.json"

# Contract enum mapping:
# 0: Submitted, 1: UnderReview, 2: Approved, 3: Rejected, 4: Disbursed, 5: Repaying, 6: Defaulted, 7: Closed
STATUS_MAP_TO_CONTRACT = {
    "PENDING": 0,
    "SUBMITTED": 0,
    "UNDERREVIEW": 1,
    "MANUAL_REVIEW": 1,
    "FRAUD_REVIEW": 1,
    "APPROVED_FOR_PROCESSING": 1,
    "APPROVED": 2,
    "REJECTED": 3,
    "DISBURSED": 4,
    "REPAYING": 5,
    "DEFAULTED": 6,
    "CLOSED": 7,
}

STATUS_MAP_FROM_CONTRACT = {
    0: "Submitted",
    1: "UnderReview",
    2: "Approved",
    3: "Rejected",
    4: "Disbursed",
    5: "Repaying",
    6: "Defaulted",
    7: "Closed",
}


class BlockchainService:
    def __init__(self):
        self.rpc_url = settings.BLOCKCHAIN_RPC_URL
        self.w3 = Web3(Web3.HTTPProvider(self.rpc_url))
        self.abi = self._load_abi()
        self.key_provider = get_key_provider(settings.KEY_PROVIDER_TYPE)
        self._nonce_lock = threading.Lock()

    def _load_abi(self) -> list:
        """Loads compiled contract ABI from project assets."""
        for p in (ABI_PATH, FALLBACK_ABI_PATH):
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, dict) and "abi" in data:
                            return data["abi"]
                        elif isinstance(data, list):
                            return data
                except Exception:
                    continue
        return []

    def is_connected(self) -> bool:
        """Returns whether the Web3 provider can connect to EVM."""
        try:
            return self.w3.is_connected()
        except Exception:
            return False

    def get_chain_id(self) -> Optional[int]:
        """Returns the connected network chain ID (e.g. 31337 for Anvil)."""
        try:
            if self.is_connected():
                return self.w3.eth.chain_id
        except Exception:
            pass
        return None

    def get_contract_address(self) -> str:
        """Returns the configured contract address from environment."""
        return settings.effective_contract_address.strip()

    def get_contract(self) -> Any:
        """Returns initialized Web3 contract instance, or None if unconfigured."""
        addr = self.get_contract_address()
        if not addr or not self.abi or not self.is_connected():
            return None
        try:
            checksum_addr = Web3.to_checksum_address(addr)
            return self.w3.eth.contract(address=checksum_addr, abi=self.abi)
        except Exception:
            return None

    def get_signer_account(self) -> Any:
        """Returns transaction recorder signing account via KeyProvider."""
        key = self.key_provider.get_recorder_key()
        return self.w3.eth.account.from_key(key)

    def get_scoring_account(self) -> Any:
        """Returns oracle scoring signer account via KeyProvider."""
        key = self.key_provider.get_scoring_key()
        return self.w3.eth.account.from_key(key)

    # --- EIP-712 ORACLE SCORE SIGNING ---

    def sign_oracle_score(
        self,
        loan_id: int,
        application_hash: str,
        risk_level: int,
        model_hash: str,
        nonce: int,
        deadline: int,
    ) -> bytes:
        """
        Generates an EIP-712 typed data signature over the RiskScore struct
        using the registered SCORING_SIGNER_KEY.
        """
        contract_addr = Web3.to_checksum_address(self.get_contract_address())
        chain_id = self.w3.eth.chain_id

        # Normalize 32-byte hashes
        clean_app_hash = application_hash if application_hash.startswith("0x") else "0x" + application_hash
        clean_model_hash = model_hash if model_hash.startswith("0x") else "0x" + model_hash
        if len(clean_model_hash) < 66:
            clean_model_hash = "0x" + clean_model_hash[2:].rjust(64, "0")

        full_message = {
            "types": {
                "EIP712Domain": [
                    {"name": "name", "type": "string"},
                    {"name": "version", "type": "string"},
                    {"name": "chainId", "type": "uint256"},
                    {"name": "verifyingContract", "type": "address"},
                ],
                "RiskScore": [
                    {"name": "loanId", "type": "uint256"},
                    {"name": "applicationHash", "type": "bytes32"},
                    {"name": "riskLevel", "type": "uint8"},
                    {"name": "modelHash", "type": "bytes32"},
                    {"name": "nonce", "type": "uint256"},
                    {"name": "deadline", "type": "uint256"},
                ],
            },
            "primaryType": "RiskScore",
            "domain": {
                "name": "MicrofinanceLoanRegistry",
                "version": "2",
                "chainId": chain_id,
                "verifyingContract": contract_addr,
            },
            "message": {
                "loanId": loan_id,
                "applicationHash": clean_app_hash,
                "riskLevel": int(risk_level),
                "modelHash": clean_model_hash,
                "nonce": int(nonce),
                "deadline": int(deadline),
            },
        }

        signable = encode_typed_data(full_message=full_message)
        scoring_key = self.key_provider.get_scoring_key()
        signed = Account.sign_message(signable, scoring_key)
        return signed.signature

    def get_borrower_consent_typed_data(self, loan_id: int, application_hash: str) -> Dict[str, Any]:
        """Returns the EIP-712 typed data payload for borrower consent signing via MetaMask."""
        contract_addr = Web3.to_checksum_address(self.get_contract_address())
        chain_id = self.w3.eth.chain_id if self.is_connected() else settings.BLOCKCHAIN_CHAIN_ID
        clean_app_hash = application_hash if application_hash.startswith("0x") else "0x" + application_hash

        return {
            "types": {
                "EIP712Domain": [
                    {"name": "name", "type": "string"},
                    {"name": "version", "type": "string"},
                    {"name": "chainId", "type": "uint256"},
                    {"name": "verifyingContract", "type": "address"},
                ],
                "BorrowerConsent": [
                    {"name": "loanId", "type": "uint256"},
                    {"name": "applicationHash", "type": "bytes32"},
                ],
            },
            "primaryType": "BorrowerConsent",
            "domain": {
                "name": "MicrofinanceLoanRegistry",
                "version": "2",
                "chainId": chain_id,
                "verifyingContract": contract_addr,
            },
            "message": {
                "loanId": loan_id,
                "applicationHash": clean_app_hash,
            },
        }

    # --- TRANSACTION BUILDER WITH EIP-1559 & NONCE SERIALIZATION ---

    def _send_transaction(self, tx_func: Any) -> Dict[str, Any]:
        """
        Builds, signs, and broadcasts transaction with serialized nonce handling,
        EIP-1559 gas fee calculation (with legacy fallback), and receipt confirmation wait.
        """
        if not self.is_connected():
            raise RuntimeError(f"EVM RPC at {self.rpc_url} is unreachable.")

        account = self.get_signer_account()
        chain_id = self.w3.eth.chain_id

        with self._nonce_lock:
            nonce = self.w3.eth.get_transaction_count(account.address, "pending")

            # Determine fee market (EIP-1559 vs Legacy)
            try:
                latest_block = self.w3.eth.get_block("latest")
                base_fee = latest_block.get("baseFeePerGas")
            except Exception:
                base_fee = None

            try:
                estimated_gas = tx_func.estimate_gas({"from": account.address})
                gas_limit = int(estimated_gas * 1.30)
            except Exception:
                gas_limit = 450000

            tx_params: Dict[str, Any] = {
                "from": account.address,
                "nonce": nonce,
                "gas": gas_limit,
                "chainId": chain_id,
            }

            if base_fee is not None:
                # EIP-1559 fee structure
                priority_fee = self.w3.eth.max_priority_fee if hasattr(self.w3.eth, "max_priority_fee") else self.w3.to_wei(2, "gwei")
                max_fee = (base_fee * 2) + priority_fee
                tx_params["maxFeePerGas"] = max_fee
                tx_params["maxPriorityFeePerGas"] = priority_fee
            else:
                # Legacy gas price
                tx_params["gasPrice"] = self.w3.eth.gas_price

            built_tx = tx_func.build_transaction(tx_params)
            signed_tx = self.w3.eth.account.sign_transaction(built_tx, private_key=account.key)
            raw_tx_hash = self.w3.eth.send_raw_transaction(signed_tx.raw_transaction)

            # Wait for receipt with configurable confirmations
            timeout = settings.BLOCKCHAIN_TIMEOUT_SECONDS
            receipt = self.w3.eth.wait_for_transaction_receipt(raw_tx_hash, timeout=timeout)

            if receipt.status != 1:
                raise RuntimeError(f"Transaction failed with status 0 on-chain (tx: {raw_tx_hash.hex()})")

            tx_hash_hex = receipt.transactionHash.hex()
            if not tx_hash_hex.startswith("0x"):
                tx_hash_hex = "0x" + tx_hash_hex

            return {
                "transaction_hash": tx_hash_hex,
                "block_number": receipt.blockNumber,
                "gas_used": receipt.gasUsed,
                "contract_address": Web3.to_checksum_address(self.get_contract_address()),
                "blockchain_network": f"{settings.BLOCKCHAIN_NETWORK_NAME} (Chain ID {chain_id})",
                "recorded_by": account.address,
                "recorded_at": datetime.now(timezone.utc),
            }

    # --- CONTRACT INTERACTION METHODS ---

    def record_scored_loan_on_chain(
        self,
        loan_id: int,
        application_hash: str,
        risk_level: int,
        model_hash: str,
        identity_hmac: str,
        borrower_signature: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Submits initial scored loan registration to v2 contract using EIP-712 oracle signature.
        """
        contract = self.get_contract()
        if not contract:
            raise ValueError("Contract is not loaded or configured.")

        # Nonce for loan scoring
        nonce = contract.functions.loanNonces(loan_id).call()
        deadline = int(datetime.now(timezone.utc).timestamp()) + 3600  # 1 hour expiry

        oracle_sig = self.sign_oracle_score(
            loan_id=loan_id,
            application_hash=application_hash,
            risk_level=risk_level,
            model_hash=model_hash,
            nonce=nonce,
            deadline=deadline,
        )

        app_bytes = HexBytes(application_hash if application_hash.startswith("0x") else "0x" + application_hash)
        mod_bytes = HexBytes(model_hash if model_hash.startswith("0x") else "0x" + model_hash)
        if len(mod_bytes) < 32:
            mod_bytes = HexBytes("0x" + mod_bytes.hex()[2:].rjust(64, "0"))
        id_bytes = HexBytes(identity_hmac if identity_hmac.startswith("0x") else "0x" + identity_hmac)
        if len(id_bytes) < 32:
            id_bytes = HexBytes("0x" + id_bytes.hex()[2:].rjust(64, "0"))

        borrower_bytes = b""
        if borrower_signature:
            borrower_bytes = HexBytes(borrower_signature if borrower_signature.startswith("0x") else "0x" + borrower_signature)

        tx_func = contract.functions.recordScoredLoan(
            loan_id,
            id_bytes,
            app_bytes,
            risk_level,
            mod_bytes,
            deadline,
            oracle_sig,
            borrower_bytes,
        )

        res = self._send_transaction(tx_func)
        res["application_hash"] = application_hash
        return res

    def update_loan_status_on_chain(
        self,
        loan_id: int,
        status_name: str,
        new_application_hash: str,
    ) -> Dict[str, Any]:
        """
        Transitions loan status on v2 contract through allowed lifecycle machine.
        """
        contract = self.get_contract()
        if not contract:
            raise ValueError("Contract is not loaded or configured.")

        norm_status = status_name.strip().upper()
        target_enum = STATUS_MAP_TO_CONTRACT.get(norm_status, 1)

        app_bytes = HexBytes(new_application_hash if new_application_hash.startswith("0x") else "0x" + new_application_hash)
        tx_func = contract.functions.updateLoanStatus(loan_id, target_enum, app_bytes)

        res = self._send_transaction(tx_func)
        res["application_hash"] = new_application_hash
        return res

    def record_borrower_consent_on_chain(
        self,
        loan_id: int,
        signature: str,
    ) -> Dict[str, Any]:
        """Submits standalone borrower consent signature to v2 contract."""
        contract = self.get_contract()
        if not contract:
            raise ValueError("Contract is not loaded or configured.")

        sig_bytes = HexBytes(signature if signature.startswith("0x") else "0x" + signature)
        tx_func = contract.functions.recordBorrowerConsent(loan_id, sig_bytes)
        return self._send_transaction(tx_func)

    def check_borrower(self, identity_hmac: str) -> Dict[str, Any]:
        """
        Queries cross-institution borrower registry for active loans, defaults, and blacklist flag.
        """
        contract = self.get_contract()
        if not contract:
            return {"active_loans": 0, "total_loans": 0, "defaults": 0, "is_blacklisted": False}

        clean_hmac = identity_hmac if identity_hmac.startswith("0x") else "0x" + identity_hmac
        id_bytes = HexBytes(clean_hmac)
        if len(id_bytes) < 32:
            id_bytes = HexBytes("0x" + id_bytes.hex()[2:].rjust(64, "0"))

        try:
            res = contract.functions.checkBorrower(id_bytes).call()
            # (activeLoanCount, totalLoans, defaultCount, isBlacklisted)
            return {
                "active_loans": int(res[0]),
                "total_loans": int(res[1]),
                "defaults": int(res[2]),
                "is_blacklisted": bool(res[3]),
            }
        except Exception:
            return {"active_loans": 0, "total_loans": 0, "defaults": 0, "is_blacklisted": False}

    def get_loan_history_from_chain(self, loan_id: int) -> List[Dict[str, Any]]:
        """Retrieves full append-only state snapshots from getLoanHistory(loanId)."""
        contract = self.get_contract()
        if not contract:
            return []

        try:
            snapshots = contract.functions.getLoanHistory(loan_id).call()
            result = []
            for s in snapshots:
                # s: (status, applicationHash, riskLevel, modelHash, timestamp, actor)
                app_hex = "0x" + s[1].hex() if isinstance(s[1], (bytes, HexBytes)) else str(s[1])
                mod_hex = "0x" + s[3].hex() if isinstance(s[3], (bytes, HexBytes)) else str(s[3])
                result.append({
                    "status_code": s[0],
                    "status": STATUS_MAP_FROM_CONTRACT.get(s[0], "Unknown"),
                    "application_hash": app_hex,
                    "risk_level": s[2],
                    "model_hash": mod_hex,
                    "timestamp": s[4],
                    "actor": s[5],
                })
            return result
        except Exception:
            return []

    def get_latest_from_chain(self, loan_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves latest state snapshot from getLatest(loanId)."""
        contract = self.get_contract()
        if not contract:
            return None

        try:
            s = contract.functions.getLatest(loan_id).call()
            app_hex = "0x" + s[1].hex() if isinstance(s[1], (bytes, HexBytes)) else str(s[1])
            mod_hex = "0x" + s[3].hex() if isinstance(s[3], (bytes, HexBytes)) else str(s[3])
            return {
                "status_code": s[0],
                "status": STATUS_MAP_FROM_CONTRACT.get(s[0], "Unknown"),
                "application_hash": app_hex,
                "risk_level": s[2],
                "model_hash": mod_hex,
                "timestamp": s[4],
                "actor": s[5],
            }
        except Exception:
            return None

    def get_loan_from_chain(self, loan_id: int) -> Optional[Dict[str, Any]]:
        """Backwards compatible getLoan(loanId) reader."""
        contract = self.get_contract()
        if not contract:
            return None

        try:
            res = contract.functions.getLoan(loan_id).call()
            hash_bytes = res[1]
            hash_hex = "0x" + hash_bytes.hex() if isinstance(hash_bytes, (bytes, HexBytes)) else str(hash_bytes)
            return {
                "loan_id": res[0],
                "application_hash": hash_hex,
                "risk_level": res[2],
                "timestamp": res[3],
                "recorded_by": res[4],
                "exists": res[5],
            }
        except Exception:
            return None

    def verify_loan_on_chain(self, loan_id: int, application_hash: str) -> bool:
        """Verifies off-chain hash matches latest smart contract anchor."""
        contract = self.get_contract()
        if not contract:
            return False

        try:
            hash_bytes = HexBytes(application_hash if application_hash.startswith("0x") else "0x" + application_hash)
            return bool(contract.functions.verifyLoan(loan_id, hash_bytes).call())
        except Exception:
            return False

    def is_loan_anchored(self, db: Session, loan_id: int) -> bool:
        """
        Robustly verifies if a loan is already anchored on-chain by cross-checking:
        1. On-chain contract storage (`loanExists(loanId)`)
        2. BlockchainOutbox CONFIRMED / SUBMITTED status
        3. BlockchainTransaction records
        """
        contract = self.get_contract()
        if contract:
            try:
                if contract.functions.loanExists(loan_id).call():
                    return True
            except Exception:
                pass

        outbox_entry = db.query(BlockchainOutbox).filter(
            BlockchainOutbox.loan_id == loan_id,
            BlockchainOutbox.status.in_([OutboxStatus.CONFIRMED, OutboxStatus.SUBMITTED]),
        ).first()
        if outbox_entry:
            return True

        tx = db.query(BlockchainTransaction).filter(BlockchainTransaction.loan_application_id == loan_id).first()
        return tx is not None

    def register_loan_on_chain(
        self,
        loan_id: int,
        application_hash: str,
        risk_level: int,
    ) -> Dict[str, Any]:
        """
        Backwards-compatible wrapper calling contract.functions.registerLoan.
        Maintains support for legacy v1 test suites and direct anchor triggers.
        """
        contract = self.get_contract()
        if not contract:
            raise ValueError("Contract is not loaded.")

        app_bytes = HexBytes(application_hash if application_hash.startswith("0x") else "0x" + application_hash)
        tx_func = contract.functions.registerLoan(loan_id, app_bytes, risk_level)
        res = self._send_transaction(tx_func)
        res["application_hash"] = application_hash
        return res

    def save_blockchain_transaction_record(
        self,
        db: Session,
        loan_id: int,
        tx_metadata: Dict[str, Any],
        status: Optional[str] = None,
    ) -> BlockchainTransaction:
        """Persists transaction metadata into PostgreSQL blockchain_transactions table."""
        record = BlockchainTransaction(
            loan_application_id=loan_id,
            transaction_hash=tx_metadata["transaction_hash"],
            contract_address=tx_metadata["contract_address"],
            blockchain_network=tx_metadata["blockchain_network"],
            blockchain_loan_id=loan_id,
            application_hash=tx_metadata["application_hash"],
            hash_version=2,
            status=status or "CONFIRMED",
            recorded_at=tx_metadata.get("recorded_at", datetime.now(timezone.utc)),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record


# Global singleton instance
blockchain_service = BlockchainService()
