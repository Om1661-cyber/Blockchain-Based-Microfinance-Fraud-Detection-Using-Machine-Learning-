"""
MicrofinanceLoanRegistry Smart Contract Deployer (Foundry + Web3.py)
===================================================================
1. Reads compiled bytecode and ABI from Foundry output (`blockchain/out/`).
2. Syncs ABI to both `backend/app/blockchain/abi/` and `blockchain/ABI/`.
3. Deploys v2 contract to target EVM network with initial roles & scoring signer.
4. Writes deployment metadata to `blockchain/deployments/<network>.json`.
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime, timezone
from web3 import Web3
from eth_account import Account

# Project paths
BLOCKCHAIN_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BLOCKCHAIN_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
ENV_FILE = BACKEND_DIR / ".env"

if ENV_FILE.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE)
    except ImportError:
        pass

RPC_URL = os.getenv("BLOCKCHAIN_RPC_URL", "http://127.0.0.1:8545")
NETWORK_NAME = os.getenv("BLOCKCHAIN_NETWORK_NAME", "Anvil Local EVM")
CHAIN_ID = int(os.getenv("BLOCKCHAIN_CHAIN_ID", "31337"))
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower().strip()
ANVIL_DEV_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
DEV_SCORING_KEY = "0x47e179ec197488593b187f80a00eb0da91f1b9d0b13f8733639f19c30a34926a"

ARTIFACT_PATH = BLOCKCHAIN_DIR / "out" / "MicrofinanceLoanRegistry.sol" / "MicrofinanceLoanRegistry.json"
ABI_TARGETS = [
    BLOCKCHAIN_DIR / "ABI" / "MicrofinanceLoanRegistry.json",
    BACKEND_DIR / "app" / "blockchain" / "abi" / "MicrofinanceLoanRegistry.json",
]
DEPLOYMENTS_DIR = BLOCKCHAIN_DIR / "deployments"


def get_deployer_key(network_chain_id: int) -> str:
    key = os.getenv("BLOCKCHAIN_PRIVATE_KEY")
    if key and key.strip():
        return key.strip()

    env = os.getenv("ENVIRONMENT", "development").lower().strip()
    if env == "development" and network_chain_id == 31337:
        print("Notice: Using default local Anvil development key (chain ID 31337).")
        return ANVIL_DEV_KEY

    print("Error: BLOCKCHAIN_PRIVATE_KEY is required for non-development environments.")
    sys.exit(1)


def get_scoring_signer_address() -> str:
    key = os.getenv("SCORING_SIGNER_KEY")
    if key and key.strip():
        try:
            return Account.from_key(key.strip()).address
        except Exception:
            pass
    # Default for development
    return Account.from_key(DEV_SCORING_KEY).address


def sync_abi(abi_data: list) -> None:
    """Synchronizes regenerated ABI to backend and blockchain directories."""
    for target in ABI_TARGETS:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(abi_data, f, indent=2)
        print(f"Synced ABI to: {target}")


def deploy() -> str:
    if not ARTIFACT_PATH.exists():
        print("Building contracts with forge...")
        import subprocess
        subprocess.run(["forge", "build"], cwd=BLOCKCHAIN_DIR, check=True)

    with open(ARTIFACT_PATH, "r", encoding="utf-8") as f:
        artifact = json.load(f)

    abi = artifact["abi"]
    bytecode = artifact["bytecode"]["object"]

    # Sync ABI
    sync_abi(abi)

    w3 = Web3(Web3.HTTPProvider(RPC_URL))
    if not w3.is_connected():
        print(f"Error: Unable to connect to blockchain node at {RPC_URL} [{NETWORK_NAME}]")
        sys.exit(1)

    network_chain_id = w3.eth.chain_id
    print(f"Connected to EVM node at {RPC_URL} [{NETWORK_NAME}] (Chain ID: {network_chain_id})")

    deployer_key = get_deployer_key(network_chain_id)
    account = w3.eth.account.from_key(deployer_key)
    scoring_signer_addr = get_scoring_signer_address()

    print(f"Deployer account    : {account.address}")
    print(f"Scoring signer addr : {scoring_signer_addr}")
    balance = w3.eth.get_balance(account.address)
    print(f"Account balance     : {w3.from_wei(balance, 'ether')} ETH")

    Contract = w3.eth.contract(abi=abi, bytecode=bytecode)
    nonce = w3.eth.get_transaction_count(account.address)
    print(f"Deploying MicrofinanceLoanRegistry v2 (nonce={nonce})...")

    tx = Contract.constructor(account.address, scoring_signer_addr).build_transaction({
        "from": account.address,
        "nonce": nonce,
        "gas": 4000000,
        "gasPrice": w3.eth.gas_price,
    })

    signed_tx = w3.eth.account.sign_transaction(tx, private_key=deployer_key)
    tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
    print(f"Deploy transaction sent: {tx_hash.hex()}")

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    contract_address = receipt.contractAddress
    print(f"\nContract deployed successfully at: {contract_address}")
    print(f"Block number: {receipt.blockNumber}, Gas used: {receipt.gasUsed}")

    # Write deployment record
    DEPLOYMENTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = NETWORK_NAME.lower().replace(" ", "_").replace("/", "_")
    if network_chain_id == 31337:
        slug = "anvil"
    deployment_file = DEPLOYMENTS_DIR / f"{slug}.json"

    deployment_data = {
        "contract_name": "MicrofinanceLoanRegistry",
        "contract_version": "2.0.0",
        "contract_address": contract_address,
        "network_name": NETWORK_NAME,
        "chain_id": network_chain_id,
        "rpc_url": RPC_URL,
        "block_number": receipt.blockNumber,
        "transaction_hash": tx_hash.hex(),
        "deployer_address": account.address,
        "scoring_signer_address": scoring_signer_addr,
        "deployed_at": datetime.now(timezone.utc).isoformat(),
        "gas_used": receipt.gasUsed,
    }

    with open(deployment_file, "w", encoding="utf-8") as f:
        json.dump(deployment_data, f, indent=2)
    print(f"Deployment record written to: {deployment_file}")

    return contract_address


if __name__ == "__main__":
    deploy()
