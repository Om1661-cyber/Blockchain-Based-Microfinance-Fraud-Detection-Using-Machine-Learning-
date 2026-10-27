"""
Cryptographic Key Management Abstraction
=========================================
Provides secure key isolation and signature generation for blockchain transactions
and EIP-712 oracle scoring payloads.

Supported Providers:
1. EnvKeyProvider: Reads keys from sanitized environment variables. Masked in logs.
2. AWSKMSKeyProvider: Enterprise AWS KMS asymmetric key provider stub.
3. VaultKeyProvider: HashiCorp Vault Transit Secrets Engine provider stub.
"""

from abc import ABC, abstractmethod
import os
from typing import Optional
from eth_account import Account
from web3 import Web3


class KeyProvider(ABC):
    """Abstract Base Class for cryptographic key management."""

    @abstractmethod
    def get_recorder_key(self) -> str:
        """Returns the private key for the blockchain transaction recorder/relayer."""
        pass

    @abstractmethod
    def get_scoring_key(self) -> str:
        """Returns the private key for the EIP-712 oracle risk scoring authority."""
        pass

    @abstractmethod
    def get_recorder_address(self) -> str:
        """Returns the public checksum address of the recorder account."""
        pass

    @abstractmethod
    def get_scoring_address(self) -> str:
        """Returns the public checksum address of the oracle scoring signer."""
        pass

    @abstractmethod
    def sign_hash(self, key_identifier: str, digest: bytes) -> bytes:
        """Signs a 32-byte hash digest using the specified key identifier."""
        pass


class EnvKeyProvider(KeyProvider):
    """
    Environment Variable Key Provider.
    Extracts keys from runtime environment with strict masking to prevent logging.
    """

    def __init__(
        self,
        recorder_key: Optional[str] = None,
        scoring_key: Optional[str] = None,
        is_dev: bool = True,
        chain_id: int = 31337,
    ):
        dev_recorder = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
        dev_scoring = "0x47e179ec197488593b187f80a00eb0da91f1b9d0b13f8733639f19c30a34926a"

        self._recorder_key = (recorder_key or os.getenv("BLOCKCHAIN_PRIVATE_KEY", "")).strip()
        if not self._recorder_key and is_dev and chain_id == 31337:
            self._recorder_key = dev_recorder

        self._scoring_key = (scoring_key or os.getenv("SCORING_SIGNER_KEY", "")).strip()
        if not self._scoring_key and is_dev and chain_id == 31337:
            self._scoring_key = dev_scoring

        if self._recorder_key and not self._recorder_key.startswith("0x"):
            self._recorder_key = "0x" + self._recorder_key
        if self._scoring_key and not self._scoring_key.startswith("0x"):
            self._scoring_key = "0x" + self._scoring_key

    def get_recorder_key(self) -> str:
        if not self._recorder_key:
            raise ValueError("Recorder private key is not configured.")
        return self._recorder_key

    def get_scoring_key(self) -> str:
        if not self._scoring_key:
            raise ValueError("Scoring signer private key is not configured.")
        return self._scoring_key

    def get_recorder_address(self) -> str:
        key = self.get_recorder_key()
        acct = Account.from_key(key)
        return Web3.to_checksum_address(acct.address)

    def get_scoring_address(self) -> str:
        key = self.get_scoring_key()
        acct = Account.from_key(key)
        return Web3.to_checksum_address(acct.address)

    def sign_hash(self, key_identifier: str, digest: bytes) -> bytes:
        if key_identifier == "scoring":
            key = self.get_scoring_key()
        elif key_identifier == "recorder":
            key = self.get_recorder_key()
        else:
            raise ValueError(f"Unknown key identifier: {key_identifier}")

        signed = Account._sign_hash(digest, key)
        return signed.signature

    def __repr__(self) -> str:
        return f"<EnvKeyProvider recorder={self.get_recorder_address()[:10]}... scoring={self.get_scoring_address()[:10]}... (keys masked)>"


class AWSKMSKeyProvider(KeyProvider):
    """
    AWS Key Management Service (KMS) Provider Stub.
    Demonstrates hardware security module (HSM) key isolation where raw private
    keys never enter backend application memory.
    """

    def __init__(self, recorder_key_id: str = "alias/microfinance-recorder", scoring_key_id: str = "alias/microfinance-scoring"):
        self.recorder_key_id = recorder_key_id
        self.scoring_key_id = scoring_key_id

    def get_recorder_key(self) -> str:
        raise NotImplementedError("KMS private keys cannot be exported from hardware security modules.")

    def get_scoring_key(self) -> str:
        raise NotImplementedError("KMS private keys cannot be exported from hardware security modules.")

    def get_recorder_address(self) -> str:
        # In production: Derived from KMS GetPublicKey API call
        return "0xKMS_RECORDER_ADDRESS_STUB_000000000000000000"

    def get_scoring_address(self) -> str:
        # In production: Derived from KMS GetPublicKey API call
        return "0xKMS_SCORING_ADDRESS_STUB_000000000000000000"

    def sign_hash(self, key_identifier: str, digest: bytes) -> bytes:
        # In production: Calls boto3 client('kms').sign(KeyId=..., Message=digest, MessageType='DIGEST', SigningAlgorithm='ECDSA_SHA_256')
        raise NotImplementedError("AWS KMS signing requires active AWS IAM credentials and KMS endpoint.")

    def __repr__(self) -> str:
        return f"<AWSKMSKeyProvider recorder_id={self.recorder_key_id} scoring_id={self.scoring_key_id}>"


class VaultKeyProvider(KeyProvider):
    """
    HashiCorp Vault Transit Engine Key Provider Stub.
    Demonstrates cryptography-as-a-service architecture via Vault API.
    """

    def __init__(self, vault_url: str = "https://vault.internal:8200", engine_path: str = "transit"):
        self.vault_url = vault_url
        self.engine_path = engine_path

    def get_recorder_key(self) -> str:
        raise NotImplementedError("Vault Transit engine keys remain protected within Vault.")

    def get_scoring_key(self) -> str:
        raise NotImplementedError("Vault Transit engine keys remain protected within Vault.")

    def get_recorder_address(self) -> str:
        return "0xVAULT_RECORDER_ADDRESS_STUB_00000000000000"

    def get_scoring_address(self) -> str:
        return "0xVAULT_SCORING_ADDRESS_STUB_00000000000000"

    def sign_hash(self, key_identifier: str, digest: bytes) -> bytes:
        raise NotImplementedError("HashiCorp Vault signing requires active Vault token and transit backend.")

    def __repr__(self) -> str:
        return f"<VaultKeyProvider vault_url={self.vault_url}>"


def get_key_provider(provider_type: Optional[str] = None) -> KeyProvider:
    """Factory creating the appropriate key provider based on environment configuration."""
    ptype = (provider_type or os.getenv("KEY_PROVIDER_TYPE", "env")).lower().strip()
    if ptype == "aws_kms":
        return AWSKMSKeyProvider()
    elif ptype == "vault":
        return VaultKeyProvider()
    return EnvKeyProvider(
        is_dev=os.getenv("ENVIRONMENT", "development").lower() == "development",
        chain_id=int(os.getenv("BLOCKCHAIN_CHAIN_ID", "31337")),
    )
