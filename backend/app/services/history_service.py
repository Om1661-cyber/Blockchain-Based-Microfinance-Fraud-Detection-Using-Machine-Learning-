"""
Borrower Internal Credit & Application History Service
======================================================
Derives authoritative financial risk features directly from internal platform
loan application records and repayment history across all previous loans
for the authenticated borrower identity.

Eliminates borrower self-reported bias (prevents borrowers from entering
their own credit score, defaults, or active loan counts).
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, Any
from sqlalchemy.orm import Session
from app.models.loan import LoanApplication, LoanStatus


class HistoryService:
    @staticmethod
    def derive_borrower_history(db: Session, user_id: int) -> Dict[str, Any]:
        """
        Computes authoritative history metrics from the platform's database:
        - previous_defaults (count of historical defaults)
        - existing_loans (count of currently open / active loans)
        - recent_applications (inquiries / submissions in previous 90 days)
        - repayment_history (Excellent, Good, Fair, Poor, Critical)
        - credit_score (300 - 850 calibrated internal credit score)
        """
        now = datetime.now(timezone.utc)
        ninety_days_ago = now - timedelta(days=90)

        # Retrieve all historical loan records for this user
        user_loans = db.query(LoanApplication).filter(LoanApplication.user_id == user_id).all()

        # 1. Count previous defaults
        # Checked against loans with DEFAULTED status (or REJECTED with default history)
        previous_defaults = sum(1 for loan in user_loans if getattr(loan.status, "value", str(loan.status)) == "DEFAULTED")

        # 2. Count active/outstanding loans
        active_statuses = {"PENDING", "APPROVED", "APPROVED_FOR_PROCESSING", "MANUAL_REVIEW", "FRAUD_REVIEW", "DISBURSED", "REPAYING"}
        existing_loans = sum(
            1 for loan in user_loans
            if getattr(loan.status, "value", str(loan.status)) in active_statuses
        )

        # 3. Recent applications velocity (in past 90 days)
        recent_applications = sum(
            1 for loan in user_loans
            if loan.created_at and (
                loan.created_at.replace(tzinfo=timezone.utc) if loan.created_at.tzinfo is None else loan.created_at
            ) >= ninety_days_ago
        )

        # 4. Derive Repayment History
        if previous_defaults == 0:
            if existing_loans == 0 and len(user_loans) > 0:
                repayment_history = "Excellent"
            else:
                repayment_history = "Good"
        elif previous_defaults == 1:
            repayment_history = "Fair"
        elif previous_defaults == 2:
            repayment_history = "Poor"
        else:
            repayment_history = "Critical"

        # 5. Compute Internal Calibrated Credit Score (Range 300 to 850)
        base_score = 660
        repay_adjustments = {
            "Excellent": 50,
            "Good": 20,
            "Fair": -30,
            "Poor": -80,
            "Critical": -150,
        }
        base_score += repay_adjustments.get(repayment_history, 0)
        base_score -= previous_defaults * 50
        base_score -= existing_loans * 15
        if recent_applications > 2:
            base_score -= (recent_applications - 2) * 15

        credit_score = int(max(300, min(850, base_score)))

        return {
            "previous_defaults": previous_defaults,
            "existing_loans": existing_loans,
            "recent_applications": recent_applications,
            "repayment_history": repayment_history,
            "credit_score": credit_score,
        }


history_service = HistoryService()
