"""
Admin Pydantic Schemas
======================
Request and response models for administrative operations:
- Loan review decisions (Approve, Reject, Manual Review)
- Aggregated database platform metrics
"""

from typing import Optional
from pydantic import BaseModel, Field


class LoanDecisionRequest(BaseModel):
    """
    Schema for administrator review decision on a loan application.
    Supported decisions: APPROVED, REJECTED, MANUAL_REVIEW.
    """
    decision: str = Field(
        ...,
        description="Target decision status. Must be one of: 'APPROVED', 'REJECTED', 'MANUAL_REVIEW'",
        examples=["APPROVED", "REJECTED", "MANUAL_REVIEW"],
    )
    notes: Optional[str] = Field(
        None,
        max_length=500,
        description="Optional administrative review notes or rationale",
    )


class AdminMetricsResponse(BaseModel):
    """
    Aggregated platform metrics computed directly from PostgreSQL.
    """
    total_applications: int
    pending_applications: int
    manual_review_applications: int
    fraud_review_applications: int
    approved_for_processing_applications: int
    approved_applications: int
    rejected_applications: int
    low_risk_count: int
    medium_risk_count: int
    high_risk_count: int
    blockchain_anchored_count: int
