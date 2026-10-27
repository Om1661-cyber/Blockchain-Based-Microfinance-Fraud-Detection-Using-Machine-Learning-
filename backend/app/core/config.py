import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BASE_DIR / ".env"

INSECURE_DEFAULT_SECRETS = {
    "temporary-secret-key-change-in-production",
    "replace-with-a-secure-random-secret-key",
    "secret",
    "changeme",
    "admin",
    "password",
}

class Settings(BaseSettings):
    PROJECT_NAME: str = "Blockchain-Based Microfinance Fraud Detection"
    API_V1_STR: str = "/api"
    ENVIRONMENT: str = "production"
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/microfinance_fraud"

    # Security
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Cryptographic keys
    IDENTITY_HMAC_KEY: str = ""
    HASH_HMAC_KEY: str = ""
    PROFILE_ENCRYPTION_KEY: str = ""
    SCORING_SIGNER_KEY: str = ""

    # CORS Configuration
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # ML Risk Thresholds
    RISK_THRESHOLD_LOW: int = 30
    RISK_THRESHOLD_HIGH: int = 70

    @property
    def effective_risk_threshold_low(self) -> int:
        for path in [BASE_DIR.parent / "ml" / "models" / "model_metadata.json", BASE_DIR / "ml" / "models" / "model_metadata.json"]:
            if path.exists():
                try:
                    import json
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if "numeric_thresholds" in data and "threshold_low" in data["numeric_thresholds"]:
                            return int(data["numeric_thresholds"]["threshold_low"])
                except Exception:
                    pass
        return self.RISK_THRESHOLD_LOW

    @property
    def effective_risk_threshold_high(self) -> int:
        for path in [BASE_DIR.parent / "ml" / "models" / "model_metadata.json", BASE_DIR / "ml" / "models" / "model_metadata.json"]:
            if path.exists():
                try:
                    import json
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if "numeric_thresholds" in data and "threshold_high" in data["numeric_thresholds"]:
                            return int(data["numeric_thresholds"]["threshold_high"])
                except Exception:
                    pass
        return self.RISK_THRESHOLD_HIGH

    # Blockchain
    BLOCKCHAIN_RPC_URL: str = "http://127.0.0.1:8545"
    BLOCKCHAIN_NETWORK_NAME: str = "Anvil Local EVM"
    BLOCKCHAIN_CONTRACT_ADDRESS: str = ""
    CONTRACT_ADDRESS: str = ""
    BLOCKCHAIN_PRIVATE_KEY: str = ""
    BLOCKCHAIN_CHAIN_ID: int = 31337
    BLOCKCHAIN_CONFIRMATIONS: int = 1
    BLOCKCHAIN_NETWORK_PROFILE: str = "anvil"
    KEY_PROVIDER_TYPE: str = "env"
    BLOCKCHAIN_TIMEOUT_SECONDS: int = 30
    BLOCKCHAIN_EXPLORER_BASE_URL: str = ""

    @property
    def effective_explorer_base_url(self) -> str:
        if self.BLOCKCHAIN_EXPLORER_BASE_URL:
            return self.BLOCKCHAIN_EXPLORER_BASE_URL.rstrip("/")
        profile = self.BLOCKCHAIN_NETWORK_PROFILE.lower().strip()
        if profile == "sepolia":
            return "https://sepolia.etherscan.io"
        elif profile == "amoy":
            return "https://amoy.polygonscan.com"
        return ""

    def get_explorer_tx_url(self, tx_hash: str) -> str:
        base = self.effective_explorer_base_url
        if base and tx_hash:
            return f"{base}/tx/{tx_hash}"
        return ""

    @property
    def effective_contract_address(self) -> str:
        return self.BLOCKCHAIN_CONTRACT_ADDRESS or self.CONTRACT_ADDRESS

    @property
    def cors_origins_list(self) -> List[str]:
        if not self.CORS_ORIGINS:
            return ["http://localhost:5173", "http://127.0.0.1:5173"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def cors_allow_credentials(self) -> bool:
        # Never allow credentials with wildcard '*' origins
        return "*" not in self.cors_origins_list

    def validate_production_invariants(self) -> None:
        """
        Validates safety invariants for production environments.
        Refuses startup if insecure defaults or configurations are detected.
        """
        env = self.ENVIRONMENT.lower().strip()
        if env == "production":
            if self.DEBUG:
                raise ValueError("Insecure configuration: DEBUG must be False in production mode.")

            secret = self.SECRET_KEY.strip()
            if not secret or secret in INSECURE_DEFAULT_SECRETS or len(secret) < 32:
                raise ValueError(
                    "Insecure configuration: A cryptographically strong SECRET_KEY (min 32 chars) "
                    "must be set in production mode."
                )

            if "*" in self.cors_origins_list:
                raise ValueError("Insecure configuration: CORS origins cannot contain wildcard '*' in production mode.")

            signer = (self.BLOCKCHAIN_PRIVATE_KEY or "").strip()
            if not signer:
                raise ValueError(
                    "Insecure configuration: BLOCKCHAIN_PRIVATE_KEY is required in production mode."
                )

    model_config = SettingsConfigDict(
        env_file=(str(ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

settings = Settings()
