"""
Rule-Based Fraud Detection & Behavioral Signal Engine
=====================================================
Evaluates deterministic financial, identity, velocity, and consistency rules
in parallel with machine learning inference to generate structured fraud signals.

Any HIGH severity signal automatically forces a manual human review flag.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.borrower_profile import BorrowerProfile
from app.services.kyc_service import kyc_service


class FraudRulesEngine:
    @staticmethod
    def evaluate_rules(
        db: Session,
        user_id: int,
        loan_amount: float,
        monthly_income: float,
        profile: Optional[BorrowerProfile] = None,
    ) -> List[Dict[str, str]]:
        """
        Runs deterministic rule evaluation against user profile and past loan records.
        Returns a list of triggered rule flags with name, severity ('HIGH', 'MEDIUM', 'LOW'),
        and explanatory description.
        """
        flags: List[Dict[str, str]] = []
        now = datetime.now(timezone.utc)

        # 1. Identity or Phone Shared Across Accounts (HIGH)
        if profile and profile.phone_hash:
            if kyc_service.is_phone_shared_across_users(db, profile.phone_hash, user_id):
                flags.append({
                    "rule": "SHARED_IDENTITY_OR_PHONE",
                    "severity": "HIGH",
                    "description": "Borrower contact number is shared across multiple distinct user accounts.",
                })

        # Fetch historical applications for this borrower
        past_loans = (
            db.query(LoanApplication)
            .filter(LoanApplication.user_id == user_id)
            .order_by(LoanApplication.created_at.desc())
            .all()
        )

        # 2. Application Velocity (7, 30, and 90 days)
        def _get_loan_dt(loan: LoanApplication) -> datetime:
            if loan.created_at.tzinfo is None:
                return loan.created_at.replace(tzinfo=timezone.utc)
            return loan.created_at

        seven_days_ago = now - timedelta(days=7)
        thirty_days_ago = now - timedelta(days=30)
        ninety_days_ago = now - timedelta(days=90)

        apps_7d = sum(1 for loan in past_loans if _get_loan_dt(loan) >= seven_days_ago)
        apps_30d = sum(1 for loan in past_loans if _get_loan_dt(loan) >= thirty_days_ago)
        apps_90d = sum(1 for loan in past_loans if _get_loan_dt(loan) >= ninety_days_ago)

        if apps_7d >= 2:
            flags.append({
                "rule": "APPLICATION_VELOCITY_7D",
                "severity": "HIGH",
                "description": f"Excessive application velocity: {apps_7d} loan applications submitted in past 7 days.",
            })
        elif apps_30d >= 3:
            flags.append({
                "rule": "APPLICATION_VELOCITY_30D",
                "severity": "MEDIUM",
                "description": f"Elevated application frequency: {apps_30d} loan applications submitted in past 30 days.",
            })
        elif apps_90d >= 5:
            flags.append({
                "rule": "APPLICATION_VELOCITY_90D",
                "severity": "HIGH",
                "description": f"Severe burst velocity: {apps_90d} loan applications submitted in past 90 days.",
            })

        # 3. Loan Amount versus Monthly Income Mismatch
        if monthly_income > 0:
            loan_income_ratio = loan_amount / monthly_income
            if loan_income_ratio >= 12.0:
                flags.append({
                    "rule": "LOAN_TO_INCOME_EXCESS",
                    "severity": "HIGH",
                    "description": f"Extreme loan-to-income mismatch: Requested loan is {loan_income_ratio:.1f}x declared monthly income (limit is 12x).",
                })
            elif loan_income_ratio >= 6.0:
                flags.append({
                    "rule": "LOAN_TO_INCOME_ELEVATED",
                    "severity": "MEDIUM",
                    "description": f"Elevated debt ratio: Requested loan is {loan_income_ratio:.1f}x declared monthly income.",
                })

        # 4. Repeated Rejected or High-Risk Applications
        rejected_or_high_risk_count = 0
        for loan in past_loans:
            status_val = getattr(loan.status, "value", str(loan.status))
            if status_val == "REJECTED":
                rejected_or_high_risk_count += 1
            elif loan.fraud_prediction:
                risk_val = getattr(loan.fraud_prediction.risk_level, "value", str(loan.fraud_prediction.risk_level))
                if risk_val == "HIGH":
                    rejected_or_high_risk_count += 1

        if rejected_or_high_risk_count >= 2:
            flags.append({
                "rule": "REPEATED_HIGH_RISK_REJECTIONS",
                "severity": "HIGH",
                "description": f"Borrower has {rejected_or_high_risk_count} prior rejected or high-risk evaluations.",
            })

        # 5. Sudden Income Change versus Previous Application
        if past_loans:
            prev_loan = past_loans[0]
            if prev_loan.monthly_income > 0:
                income_diff_ratio = abs(monthly_income - prev_loan.monthly_income) / prev_loan.monthly_income
                if income_diff_ratio >= 1.0:
                    flags.append({
                        "rule": "SUDDEN_INCOME_CHANGE",
                        "severity": "MEDIUM",
                        "description": (
                            f"Discrepancy with prior application: Monthly income changed by {income_diff_ratio * 100:.0f}% "
                            f"(₹{prev_loan.monthly_income:,.0f} vs ₹{monthly_income:,.0f})."
                        ),
                    })

        return flags

    @staticmethod
    def has_high_severity(flags: List[Dict[str, str]]) -> bool:
        return any(flag.get("severity") == "HIGH" for flag in flags)


fraud_rules_engine = FraudRulesEngine()
