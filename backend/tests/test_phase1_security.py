"""
Unit & Integration Tests for Phase 1: Security Invariants and Defaults
======================================================================
Verifies production mode refusal on insecure settings, safe CORS credential
handling, network name configurability, and deployment key rules.
"""

import pytest
from app.core.config import Settings, INSECURE_DEFAULT_SECRETS
from blockchain.deploy import get_deployer_key, ANVIL_DEV_KEY


def test_production_refuses_default_secret_key():
    """Production mode must refuse startup if SECRET_KEY is default or too short."""
    for bad_secret in INSECURE_DEFAULT_SECRETS:
        s = Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            SECRET_KEY=bad_secret,
            CORS_ORIGINS="https://app.example.com",
            BLOCKCHAIN_PRIVATE_KEY="0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
        )
        with pytest.raises(ValueError, match="SECRET_KEY"):
            s.validate_production_invariants()

    # Too short secret key (< 32 chars)
    s_short = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="short-secret-key-123",
        CORS_ORIGINS="https://app.example.com",
        BLOCKCHAIN_PRIVATE_KEY="0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
    )
    with pytest.raises(ValueError, match="SECRET_KEY"):
        s_short.validate_production_invariants()


def test_production_refuses_debug_true():
    """Production mode must refuse startup if DEBUG is True."""
    s = Settings(
        ENVIRONMENT="production",
        DEBUG=True,
        SECRET_KEY="a-very-long-production-grade-secret-key-at-least-32-chars",
        CORS_ORIGINS="https://app.example.com",
        BLOCKCHAIN_PRIVATE_KEY="0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
    )
    with pytest.raises(ValueError, match="DEBUG must be False in production mode"):
        s.validate_production_invariants()


def test_production_refuses_cors_wildcard():
    """Production mode must refuse startup if CORS origins contains wildcard '*'."""
    s = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="a-very-long-production-grade-secret-key-at-least-32-chars",
        CORS_ORIGINS="*",
        BLOCKCHAIN_PRIVATE_KEY="0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
    )
    with pytest.raises(ValueError, match="CORS origins cannot contain wildcard"):
        s.validate_production_invariants()


def test_production_refuses_missing_blockchain_signer():
    """Production mode must refuse startup if no blockchain signer private key is configured."""
    s = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="a-very-long-production-grade-secret-key-at-least-32-chars",
        CORS_ORIGINS="https://app.example.com",
        BLOCKCHAIN_PRIVATE_KEY="",
    )
    with pytest.raises(ValueError, match="BLOCKCHAIN_PRIVATE_KEY is required in production mode"):
        s.validate_production_invariants()


def test_cors_credentials_safety():
    """Credentials must NEVER be allowed when CORS origins contains wildcard '*'."""
    s_wildcard = Settings(
        ENVIRONMENT="development",
        DEBUG=True,
        CORS_ORIGINS="*",
    )
    assert s_wildcard.cors_allow_credentials is False

    s_explicit = Settings(
        ENVIRONMENT="development",
        DEBUG=True,
        CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173",
    )
    assert s_explicit.cors_allow_credentials is True


def test_production_valid_configuration_passes():
    """Valid production settings pass validation without error."""
    s = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="a-very-long-production-grade-secret-key-at-least-32-chars",
        CORS_ORIGINS="https://app.example.com,https://admin.example.com",
        BLOCKCHAIN_PRIVATE_KEY="0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
    )
    # Should not raise any exception
    s.validate_production_invariants()


def test_blockchain_network_name_configurable():
    """BLOCKCHAIN_NETWORK_NAME should be configurable via settings."""
    s = Settings(BLOCKCHAIN_NETWORK_NAME="Polygon Amoy Testnet")
    assert s.BLOCKCHAIN_NETWORK_NAME == "Polygon Amoy Testnet"


def test_deploy_script_key_rules(monkeypatch):
    """Deploy script only permits default Anvil key if ENVIRONMENT=development and chain ID is 31337."""
    monkeypatch.delenv("BLOCKCHAIN_PRIVATE_KEY", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert get_deployer_key(31337) == ANVIL_DEV_KEY

    # Non-31337 chain ID in development must exit
    with pytest.raises(SystemExit):
        get_deployer_key(11155111)

    # Production environment without key must exit
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(SystemExit):
        get_deployer_key(31337)

    # If explicit key provided, it should return that key in any environment
    custom_key = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    monkeypatch.setenv("BLOCKCHAIN_PRIVATE_KEY", custom_key)
    assert get_deployer_key(11155111) == custom_key
