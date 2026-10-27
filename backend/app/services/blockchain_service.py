"""
Blockchain Service (Web3.py + Anvil EVM)
=========================================
Manages connection to local Anvil EVM, loads compiled MicrofinanceLoanRegistry ABI,
submits real signed transactions, retrieves on-chain audit records, and verifies
off-chain application hashes against immutable blockchain anchors.

STRICT PRIVACY ENFORCEMENT:
No personal or sensitive financial data is ever transmitted to the blockchain.
Only the 32-byte SHA-256 application hash, categorical risk tier (0, 1, 2),
timestamp, and recorder address are stored on-chain.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, Optional
from hexbytes import HexBytes
from web3 import Web3
from web3.exceptions import ContractLogicError, Web3Exception
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.blockchain_transaction import BlockchainTransaction

# Path to compiled MicrofinanceLoanRegistry ABI
ABI_PATH = Path(__file__).resolve().parent.parent / "blockchain" / "abi" / "MicrofinanceLoanRegistry.json"
FALLBACK_ABI_PATH = Path(__file__).resolve().parent.parent.parent.parent / "blockchain" / "ABI" / "MicrofinanceLoanRegistry.json"

# Default Anvil Account #0 local development private key
DEFAULT_ANVIL_DEV_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"


class BlockchainService:
    def __init__(self):
        self.rpc_url = settings.BLOCKCHAIN_RPC_URL
        self.w3 = Web3(Web3.HTTPProvider(self.rpc_url))
        self.abi = self._load_abi()

    def _load_abi(self) -> list:
        """Loads compiled contract ABI from project assets."""
        for p in (ABI_PATH, FALLBACK_ABI_PATH):
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        return json.load(f)
                except Exception:
                    continue
        return []

    def is_connected(self) -> bool:
        """Returns whether the Web3 provider can connect to Anvil."""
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
        """
        Returns signing account using BLOCKCHAIN_PRIVATE_KEY or local Anvil dev account.
        Never commits or exposes private keys to clients.
        """
        key = settings.BLOCKCHAIN_PRIVATE_KEY.strip()
        if not key:
            local_rpc = self.rpc_url.startswith("http://127.0.0.1:") or self.rpc_url.startswith("http://localhost:")
            if not (settings.DEBUG and local_rpc and self.get_chain_id() == 31337):
                raise RuntimeError(
                    "BLOCKCHAIN_PRIVATE_KEY must be configured for non-local networks. "
                    "The built-in Anvil test key is allowed only for local chain ID 31337 while DEBUG is enabled."
                )
            key = DEFAULT_ANVIL_DEV_KEY
        if not key.startswith("0x"):
            key = "0x" + key
        return self.w3.eth.account.from_key(key)

    def register_loan_on_chain(
        self,
        loan_id: int,
        application_hash: str,
        risk_level: int,
    ) -> Dict[str, Any]:
        """
        Signs and submits a real registerLoan() transaction to Anvil.
        Waits for transaction receipt and returns actual blockchain metadata.
        Raises ValueError or RuntimeError if node is offline or contract is missing.
        """
        if not self.is_connected():
            raise RuntimeError(
                f"Blockchain node (Anvil) is offline. Unable to reach RPC at {self.rpc_url}. "
                "Ensure Anvil is running on port 8545."
            )

        contract = self.get_contract()
        if not contract:
            raise ValueError(
                "MicrofinanceLoanRegistry contract address is not configured. "
                "Deploy the contract to Anvil via Remix IDE and set BLOCKCHAIN_CONTRACT_ADDRESS."
            )

        # Convert 0x-prefixed hex string to bytes32 HexBytes
        if application_hash.startswith("0x"):
            hash_bytes = HexBytes(application_hash)
        else:
            hash_bytes = HexBytes("0x" + application_hash)

        if len(hash_bytes) != 32:
            raise ValueError(f"Application hash must be exactly 32 bytes (got {len(hash_bytes)})")

        chain_id = self.w3.eth.chain_id
        if chain_id != settings.BLOCKCHAIN_CHAIN_ID:
            raise RuntimeError(
                f"Connected chain ID {chain_id} does not match configured "
                f"BLOCKCHAIN_CHAIN_ID {settings.BLOCKCHAIN_CHAIN_ID}. Refusing to submit transaction."
            )
        account = self.get_signer_account()

        # Build transaction
        nonce = self.w3.eth.get_transaction_count(account.address)
        gas_price = self.w3.eth.gas_price

        tx_func = contract.functions.registerLoan(loan_id, hash_bytes, risk_level)
        try:
            estimated_gas = tx_func.estimate_gas({"from": account.address})
            gas_limit = int(estimated_gas * 1.25)
        except Exception:
            gas_limit = 350000

        tx_data = tx_func.build_transaction({
            "from": account.address,
            "nonce": nonce,
            "gas": gas_limit,
            "gasPrice": gas_price,
            "chainId": chain_id,
        })

        # Sign and send transaction
        signed_tx = self.w3.eth.account.sign_transaction(tx_data, private_key=account.key)
        raw_tx_hash = self.w3.eth.send_raw_transaction(signed_tx.raw_transaction)

        # Wait for actual receipt on Anvil
        receipt = self.w3.eth.wait_for_transaction_receipt(raw_tx_hash, timeout=15)

        if receipt.status != 1:
            raise RuntimeError(
                f"Blockchain transaction failed with status 0 (tx: {raw_tx_hash.hex()})"
            )

        tx_hash_hex = receipt.transactionHash.hex()
        if not tx_hash_hex.startswith("0x"):
            tx_hash_hex = "0x" + tx_hash_hex

        contract_addr = Web3.to_checksum_address(self.get_contract_address())

        return {
            "transaction_hash": tx_hash_hex,
            "block_number": receipt.blockNumber,
            "gas_used": receipt.gasUsed,
            "contract_address": contract_addr,
            "blockchain_network": f"{settings.BLOCKCHAIN_NETWORK_NAME} (Chain ID {chain_id})",
            "application_hash": application_hash,
            "recorded_by": account.address,
            "recorded_at": datetime.now(timezone.utc),
        }

    def get_loan_from_chain(self, loan_id: int) -> Optional[Dict[str, Any]]:
        """
        Reads stored audit tuple directly from smart contract getLoan(loanId).
        Returns None if unconfigured or loan record does not exist.
        """
        contract = self.get_contract()
        if not contract:
            return None

        try:
            res = contract.functions.getLoan(loan_id).call()
            # res: (loanId, applicationHash, riskLevel, timestamp, recordedBy, exists)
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
        except ContractLogicError:
            # Reverted (e.g. record does not exist)
            return None
        except Exception:
            return None

    def verify_loan_on_chain(self, loan_id: int, application_hash: str) -> bool:
        """
        Calls smart contract verifyLoan(loanId, applicationHash) view function.
        Returns True if on-chain hash matches supplied hash, False otherwise.
        """
        contract = self.get_contract()
        if not contract:
            return False

        try:
            if application_hash.startswith("0x"):
                hash_bytes = HexBytes(application_hash)
            else:
                hash_bytes = HexBytes("0x" + application_hash)

            return bool(contract.functions.verifyLoan(loan_id, hash_bytes).call())
        except Exception:
            return False

    def save_blockchain_transaction_record(
        self,
        db: Session,
        loan_id: int,
        tx_metadata: Dict[str, Any],
    ) -> BlockchainTransaction:
        """
        Persists real blockchain transaction audit metadata into PostgreSQL blockchain_transactions table.
        """
        record = BlockchainTransaction(
            loan_application_id=loan_id,
            transaction_hash=tx_metadata["transaction_hash"],
            contract_address=tx_metadata["contract_address"],
            blockchain_network=tx_metadata["blockchain_network"],
            blockchain_loan_id=loan_id,
            application_hash=tx_metadata["application_hash"],
            recorded_at=tx_metadata.get("recorded_at", datetime.now(timezone.utc)),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record


# Global singleton instance
blockchain_service = BlockchainService()
