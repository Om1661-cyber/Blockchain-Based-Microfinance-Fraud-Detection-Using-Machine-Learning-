"""Blockchain Pydantic Schemas"""

from datetime import datetime
from pydantic import BaseModel

class BlockchainTransactionResponse(BaseModel):
    id: int
    loan_application_id: int
    transaction_hash: str
    contract_address: str
    blockchain_network: str
    blockchain_loan_id: int
    application_hash: str
    recorded_at: datetime

    class Config:
        from_attributes = True

class BlockchainVerificationResponse(BaseModel):
    verified: bool
    loan_id: int
    computed_application_hash: str
    blockchain_application_hash: str
    transaction_hash: str
    message: str
