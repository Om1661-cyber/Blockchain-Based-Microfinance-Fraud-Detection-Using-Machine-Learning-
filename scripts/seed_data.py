"""
JanSeva Microfinance Demonstration Seed & Tamper-Audit Script
============================================================
Populates production-realistic microfinance data:
1. Five role accounts (Borrower, Loan Officer, Auditor, Regulator, Admin).
2. Joint-Liability Self-Help Lending Group (SHG).
3. Verified KYC Identity Profile.
4. Multi-state loan portfolio (Approved, Manual Review, Fraud Review, Disbursed).
5. Anchors loans onto EVM smart contract via outbox worker.
6. Includes built-in tamper detection verification.

Usage:
    py scripts/seed_data.py
    py scripts/seed_data.py --tamper-demo
"""

import argparse
from datetime import datetime, timezone
import json
import os
import sys

# Ensure repository root is in sys.path
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.database.database import SessionLocal
from app.models.user import User, UserRole
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.models.group import Group, GroupMember
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus
from app.core.security import get_password_hash, verify_canonical_application_hash
from app.core.encryption import encrypt_field, compute_hmac
from app.services.blockchain_service import blockchain_service
from app.services.blockchain_worker import blockchain_worker
from app.services.loan_service import generate_canonical_application_hash


def seed_all():
    print("================================================================")
    print("[*] Starting JanSeva Microfinance Platform Demo Data Seeding")
    print("================================================================")

    db = SessionLocal()
    try:
        # -------------------------------------------------------------
        # 1. SEED ACCOUNTS FOR ALL 5 ROLES
        # -------------------------------------------------------------
        roles_data = [
            ("borrower@janseva.org", "BorrowerPass123!", UserRole.BORROWER, "Sunita Devi"),
            ("officer@janseva.org", "OfficerPass123!", UserRole.LOAN_OFFICER, "Rajesh Sharma (Underwriter)"),
            ("auditor@janseva.org", "AuditorPass123!", UserRole.AUDITOR, "Anita Desai (Auditor)"),
            ("regulator@janseva.org", "RegulatorPass123!", UserRole.REGULATOR, "RBI Officer Gupta"),
            ("admin@janseva.org", "AdminPass123!", UserRole.ADMIN, "System Administrator"),
        ]

        users = {}
        for email, pwd, role, name in roles_data:
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(
                    name=name,
                    email=email,
                    password_hash=get_password_hash(pwd),
                    role=role,
                )
                db.add(u)
                db.commit()
                db.refresh(u)
                print(f"  [+] Created user: {email} [{role.value}]")
            else:
                users[role.value] = u
                print(f"  [.] Existing user: {email} [{role.value}]")
            users[role.value] = u

        borrower = users[UserRole.BORROWER.value]
        officer = users[UserRole.LOAN_OFFICER.value]
        admin = users[UserRole.ADMIN.value]

        # -------------------------------------------------------------
        # 2. SEED BORROWER KYC PROFILE (Verified by Officer)
        # -------------------------------------------------------------
        profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == borrower.id).first()
        national_id_hmac = compute_hmac("AADHAAR-8888-7777-6666")
        if not profile:
            profile = BorrowerProfile(
                user_id=borrower.id,
                full_name_encrypted=encrypt_field("Sunita Devi"),
                phone_encrypted=encrypt_field("9876543210"),
                phone_hash=compute_hmac("9876543210"),
                national_id_hmac=national_id_hmac,
                kyc_status=KYCStatus.VERIFIED,
                kyc_verified_at=datetime.now(timezone.utc),
                kyc_verified_by=officer.id,
            )
            db.add(profile)
            db.commit()
            db.refresh(profile)
            print("  [+] Created verified KYC profile for borrower Sunita Devi")
        else:
            profile.kyc_status = KYCStatus.VERIFIED
            profile.kyc_verified_by = officer.id
            db.commit()
            print("  [.] Verified existing KYC profile for borrower")

        # -------------------------------------------------------------
        # 3. SEED SELF-HELP GROUP (Group Lending)
        # -------------------------------------------------------------
        group = db.query(Group).filter(Group.name == "JanSeva Mahila SHG #1").first()
        if not group:
            group = Group(
                name="JanSeva Mahila SHG #1",
                leader_id=borrower.id,
            )
            db.add(group)
            db.commit()
            db.refresh(group)

            # Add borrower to group
            gm = GroupMember(
                group_id=group.id,
                user_id=borrower.id,
            )
            db.add(gm)
            db.commit()
            print("  [+] Created Self-Help Group and added borrower as Leader")

        # -------------------------------------------------------------
        # 4. SEED SAMPLE MULTI-STATE LOAN PORTFOLIO
        # -------------------------------------------------------------
        loans_seed_specs = [
            {
                "loan_amount": 25000.0,
                "duration": 12,
                "income": 22000.0,
                "purpose": "Dairy buffalo livestock purchase",
                "status": LoanStatus.APPROVED,
                "risk_tier": RiskLevel.LOW,
                "prob": 0.08,
                "score": 8.0,
            },
            {
                "loan_amount": 40000.0,
                "duration": 6,
                "income": 16000.0,
                "purpose": "Kirana store seasonal inventory",
                "status": LoanStatus.MANUAL_REVIEW,
                "risk_tier": RiskLevel.MEDIUM,
                "prob": 0.42,
                "score": 42.0,
            },
            {
                "loan_amount": 65000.0,
                "duration": 6,
                "income": 12000.0,
                "purpose": "Rapid equipment purchase",
                "status": LoanStatus.FRAUD_REVIEW,
                "risk_tier": RiskLevel.HIGH,
                "prob": 0.85,
                "score": 85.0,
            },
            {
                "loan_amount": 15000.0,
                "duration": 6,
                "income": 19000.0,
                "purpose": "Sewing machines for tailoring unit",
                "status": LoanStatus.PENDING,
                "risk_tier": RiskLevel.LOW,
                "prob": 0.11,
                "score": 11.0,
            },
        ]

        seeded_loans = []
        for spec in loans_seed_specs:
            loan = (
                db.query(LoanApplication)
                .filter(
                    LoanApplication.user_id == borrower.id,
                    LoanApplication.purpose == spec["purpose"],
                )
                .first()
            )
            if not loan:
                loan = LoanApplication(
                    user_id=borrower.id,
                    age=32,
                    loan_amount=spec["loan_amount"],
                    loan_duration_months=spec["duration"],
                    purpose=spec["purpose"],
                    monthly_income=spec["income"],
                    employment_type="Self-Employed",
                    existing_loans=0,
                    previous_defaults=0,
                    credit_score=710,
                    recent_applications=0,
                    repayment_history="Good",
                    group_id=group.id,
                    status=spec["status"],
                    hash_version=2,
                )
                db.add(loan)
                db.commit()
                db.refresh(loan)

                pred = FraudPrediction(
                    loan_application_id=loan.id,
                    risk_level=spec["risk_tier"],
                    fraud_probability=spec["prob"],
                    risk_score=spec["score"],
                    model_hash="0x34a5d8719cb4256f8e7921a5c68b4491de5c9071fe2a39281a8c87123956bf10",
                )
                db.add(pred)
                db.commit()

                # Queue on-chain anchoring outbox item
                app_hash = generate_canonical_application_hash(loan, pred, hash_version=2)
                outbox_payload = {
                    "application_hash": app_hash,
                    "risk_level": 0 if spec["risk_tier"] == RiskLevel.LOW else (1 if spec["risk_tier"] == RiskLevel.MEDIUM else 2),
                    "model_hash": pred.model_hash,
                    "identity_hmac": profile.national_id_hmac,
                    "borrower_signature": None,
                }
                outbox_entry = BlockchainOutbox(
                    loan_id=loan.id,
                    action="RECORD_SCORED_LOAN",
                    payload=json.dumps(outbox_payload),
                    status=OutboxStatus.PENDING,
                )
                db.add(outbox_entry)
                db.commit()
                print(f"  [+] Seeded Loan #{loan.id} [INR {loan.loan_amount:,.0f}] -> {loan.status.value}")
            seeded_loans.append(loan)

        # -------------------------------------------------------------
        # 5. PROCESS PENDING OUTBOX ON-CHAIN
        # -------------------------------------------------------------
        print("  [*] Processing blockchain outbox queue onto EVM smart contract...")
        try:
            confirmed_cnt = blockchain_worker.process_pending_outbox(db, limit=20)
            print(f"  [+] Successfully anchored {confirmed_cnt} transactions on-chain.")
        except Exception as e:
            print(f"  [!] Outbox anchoring notice: {e}")

        print("================================================================")
        print("[+] Demo Seeding Complete!")
        print("Demo Accounts:")
        print("  * Borrower:      borrower@janseva.org  / BorrowerPass123!")
        print("  * Loan Officer:  officer@janseva.org   / OfficerPass123!")
        print("  * Auditor:       auditor@janseva.org   / AuditorPass123!")
        print("  * Regulator:     regulator@janseva.org / RegulatorPass123!")
        print("  * Administrator: admin@janseva.org     / AdminPass123!")
        print("================================================================")

        return seeded_loans

    finally:
        db.close()


def run_tamper_demo():
    print("================================================================")
    print("[*] DEMONSTRATION: Tamper Detection via Blockchain Audit Anchor")
    print("================================================================")
    db = SessionLocal()
    try:
        # Find an anchored loan
        anchored_tx = db.query(BlockchainTransaction).order_by(BlockchainTransaction.id.desc()).first()
        if not anchored_tx or not anchored_tx.loan_application_id:
            print("No anchored blockchain transaction found. Run seed first.")
            return

        loan = db.query(LoanApplication).filter(LoanApplication.id == anchored_tx.loan_application_id).first()
        print(f"Auditing Loan #{loan.id} (Original Amount: INR {loan.loan_amount:,.2f})")

        def verify_loan(l):
            comp_hash = generate_canonical_application_hash(l, l.fraud_prediction, hash_version=2)
            latest = blockchain_service.get_latest_from_chain(l.id)
            if not latest:
                return {"verified": False, "status": "NOT_FOUND", "message": "No on-chain record found."}
            on_chain_hash = latest["application_hash"]
            matched = verify_canonical_application_hash(l, on_chain_hash, l.fraud_prediction)
            return {
                "verified": matched,
                "status": "VALID" if matched else "TAMPER_DETECTED",
                "computed_hash": comp_hash,
                "blockchain_hash": on_chain_hash,
                "message": "Off-chain data matches immutable blockchain anchor" if matched else "Cryptographic hash mismatch! Data has been modified in database."
            }

        # 1. Verify before tampering
        res_clean = verify_loan(loan)
        print(f"1. Pre-tamper on-chain verification:")
        print(f"   Verified:        {res_clean.get('verified')}")
        print(f"   Status:          {res_clean.get('status')}")
        print(f"   Computed Hash:   {res_clean.get('computed_hash')}")
        print(f"   Blockchain Hash: {res_clean.get('blockchain_hash')}")
        print(f"   Message:         {res_clean.get('message')}")
        assert res_clean.get("verified"), "Initial verification failed!"

        # 2. Simulate rogue database modification
        original_amount = loan.loan_amount
        tampered_amount = original_amount + 50000.0
        print(f"\n2. Simulating rogue SQL UPDATE: Setting loan_amount to INR {tampered_amount:,.2f}...")
        loan.loan_amount = tampered_amount
        db.commit()

        # 3. Verify after tampering
        res_tampered = verify_loan(loan)
        print(f"\n3. Post-tamper on-chain verification:")
        print(f"   Verified:        {res_tampered.get('verified')}")
        print(f"   Status:          {res_tampered.get('status')}")
        print(f"   Computed Hash:   {res_tampered.get('computed_hash')}")
        print(f"   Blockchain Hash: {res_tampered.get('blockchain_hash')}")
        print(f"   Message:         {res_tampered.get('message')}")
        assert not res_tampered.get("verified"), "Security Failure: Tamper was not detected!"
        print("\n[+] SECURITY GUARANTEE CONFIRMED: Cryptographic hash mismatch caught instantly.")

        # Revert change
        loan.loan_amount = original_amount
        db.commit()
        print(f"   (Restored loan_amount back to INR {original_amount:,.2f})")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="JanSeva Seed & Tamper Utility")
    parser.add_argument("--tamper-demo", action="store_true", help="Run tamper detection verification")
    args = parser.parse_args()

    if args.tamper_demo:
        run_tamper_demo()
    else:
        seed_all()
