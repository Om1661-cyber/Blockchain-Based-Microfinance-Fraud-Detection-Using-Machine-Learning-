"""API Routers Package"""

from fastapi import APIRouter
from app.api.auth import router as auth_router
from app.api.loans import router as loans_router
from app.api.fraud import router as fraud_router
from app.api.admin import router as admin_router
from app.api.blockchain import router as blockchain_router
from app.api.wallet import router as wallet_router
from app.api.kyc import router as kyc_router
from app.api.groups import router as groups_router
from app.api.audit import router as audit_router
from app.api.privacy import router as privacy_router

api_router = APIRouter()
api_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
api_router.include_router(loans_router, prefix="/loans", tags=["Loans"])
api_router.include_router(fraud_router, prefix="/fraud", tags=["Fraud Detection"])
api_router.include_router(admin_router, prefix="/admin", tags=["Admin"])
api_router.include_router(blockchain_router, prefix="/blockchain", tags=["Blockchain"])
api_router.include_router(wallet_router, prefix="/wallet", tags=["Wallet"])
api_router.include_router(kyc_router)
api_router.include_router(groups_router)
api_router.include_router(audit_router, prefix="/audit", tags=["Audit"])
api_router.include_router(privacy_router, prefix="/privacy", tags=["Privacy"])
