"""Pydantic Schemas Package"""

from app.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    UserProfileResponse,
    TokenResponse,
)
from app.schemas.loan import (
    LoanApplicationCreate,
    LoanApplicationResponse,
)
from app.schemas.fraud import (
    FraudPredictionResponse,
    FraudEvaluationResult,
)
from app.schemas.blockchain import (
    BlockchainTransactionResponse,
    BlockchainVerificationResponse,
)
from app.schemas.admin import (
    LoanDecisionRequest,
    AdminMetricsResponse,
)

__all__ = [
    "UserRegisterRequest",
    "UserLoginRequest",
    "UserProfileResponse",
    "TokenResponse",
    "LoanApplicationCreate",
    "LoanApplicationResponse",
    "FraudPredictionResponse",
    "FraudEvaluationResult",
    "BlockchainTransactionResponse",
    "BlockchainVerificationResponse",
    "LoanDecisionRequest",
    "AdminMetricsResponse",
]
