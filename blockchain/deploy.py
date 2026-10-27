"""
MicrofinanceLoanRegistry Smart Contract Deployer
Compiles MicrofinanceLoanRegistry.sol using solcx and deploys to configured EVM node.
"""

import os
import sys
from pathlib import Path
import solcx
from web3 import Web3

# Load backend .env if available
backend_env = Path(__file__).resolve().parent.parent / "backend" / ".env"
if backend_env.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(backend_env)
    except ImportError:
        pass

RPC_URL = os.getenv("BLOCKCHAIN_RPC_URL", "http://127.0.0.1:8545")
NETWORK_NAME = os.getenv("BLOCKCHAIN_NETWORK_NAME", "Anvil Local EVM")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower().strip()
ANVIL_DEV_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
CONTRACT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contracts", "MicrofinanceLoanRegistry.sol")


def get_deployer_key(chain_id: int) -> str:
    key = os.getenv("BLOCKCHAIN_PRIVATE_KEY")
    if key and key.strip():
        return key.strip()

    env = os.getenv("ENVIRONMENT", "development").lower().strip()
    # The built-in Anvil key may only be used when ENVIRONMENT=development and chain ID is 31337
    if env == "development" and chain_id == 31337:
        print("Notice: Using default local Anvil development key (chain ID 31337, development mode).")
        return ANVIL_DEV_KEY

    print("Error: BLOCKCHAIN_PRIVATE_KEY environment variable is required for deployment in non-development environments.")
    sys.exit(1)


def deploy():
    w3 = Web3(Web3.HTTPProvider(RPC_URL))
    if not w3.is_connected():
        print(f"Error: Unable to connect to blockchain node at {RPC_URL} ({NETWORK_NAME})")
        sys.exit(1)

    chain_id = w3.eth.chain_id
    print(f"Connected to EVM node at {RPC_URL} [{NETWORK_NAME}] (Chain ID: {chain_id})")

    deployer_key = get_deployer_key(chain_id)
    account = w3.eth.account.from_key(deployer_key)
    print(f"Deployer account: {account.address}")
    balance = w3.eth.get_balance(account.address)
    print(f"Account balance: {w3.from_wei(balance, 'ether')} ETH")

    print(f"Compiling {CONTRACT_PATH} with Solidity 0.8.20...")
    compiled = solcx.compile_files([CONTRACT_PATH], solc_version="0.8.20")
    contract_key = None
    for k in compiled.keys():
        if "MicrofinanceLoanRegistry" in k and not k.endswith(":MicrofinanceFraud"):
            contract_key = k
            break

    if not contract_key:
        print("Error: MicrofinanceLoanRegistry contract not found in compiled output.")
        sys.exit(1)

    contract_interface = compiled[contract_key]
    abi = contract_interface["abi"]
    bytecode = contract_interface["bin"]

    Contract = w3.eth.contract(abi=abi, bytecode=bytecode)

    nonce = w3.eth.get_transaction_count(account.address)
    print(f"Deploying contract (nonce={nonce})...")

    tx = Contract.constructor().build_transaction({
        "from": account.address,
        "nonce": nonce,
        "gas": 3000000,
        "gasPrice": w3.eth.gas_price,
    })

    signed_tx = w3.eth.account.sign_transaction(tx, private_key=deployer_key)
    tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
    print(f"Deploy transaction sent: {tx_hash.hex()}")

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    contract_address = receipt.contractAddress
    print(f"Contract deployed successfully at: {contract_address}")
    print(f"Block number: {receipt.blockNumber}, Gas used: {receipt.gasUsed}")
    return contract_address


if __name__ == "__main__":
    deploy()
