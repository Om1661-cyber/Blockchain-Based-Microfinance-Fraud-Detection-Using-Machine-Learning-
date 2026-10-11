"""Admin Dashboard & Review Endpoints"""

from fastapi import APIRouter

router = APIRouter()

@router.get("/metrics")
def get_metrics():
    return {"message": "Admin metrics initialized (Phase 14)"}
