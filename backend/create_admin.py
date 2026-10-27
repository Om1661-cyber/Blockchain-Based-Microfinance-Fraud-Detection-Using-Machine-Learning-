"""
Controlled Development Admin Creation Utility
=============================================
Safely provisions an administrative user (UserRole.ADMIN) directly in PostgreSQL.
Does not hardcode credentials. Supports both interactive prompt and CLI flags.

Usage:
    Interactive mode:
        python backend/create_admin.py

    Non-interactive / automated mode:
        python backend/create_admin.py --name "System Admin" --email "admin@example.com" --password "AdminPass123"
"""

import argparse
import getpass
import os
import sys

# Ensure backend root is discoverable
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.database.database import SessionLocal
from app.models.user import UserRole
from app.schemas.auth import UserRegisterRequest
from app.services import auth_service


def create_admin(name: str, email: str, password: str) -> None:
    db = SessionLocal()
    try:
        normalized_email = email.strip().lower()
        if len(password) < 8:
            print("ERROR: Password must be at least 8 characters long.")
            sys.exit(1)

        existing = auth_service.get_user_by_email(db, normalized_email)
        if existing:
            if existing.role == UserRole.ADMIN:
                print(f"NOTICE: User '{normalized_email}' already exists as an ADMIN (User ID {existing.id}).")
            else:
                print(f"NOTICE: User '{normalized_email}' exists as {existing.role.value}. Promoting to ADMIN...")
                existing.role = UserRole.ADMIN
                db.commit()
                print(f"SUCCESS: User '{normalized_email}' promoted to ADMIN.")
            return

        user_in = UserRegisterRequest(
            name=name,
            email=normalized_email,
            password=password,
        )
        user = auth_service.create_user(db, user_in, role=UserRole.ADMIN)
        print("========================================================")
        print("           ADMIN ACCOUNT PROVISIONED                    ")
        print("========================================================")
        print(f"  User ID     : {user.id}")
        print(f"  Name        : {user.name}")
        print(f"  Email       : {user.email}")
        print(f"  Role        : {user.role.value}")
        print("========================================================")
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Create initial development admin account.")
    parser.add_argument("--name", help="Admin full name")
    parser.add_argument("--email", help="Admin email address")
    parser.add_argument("--password", help="Admin password (min 8 chars)")

    args = parser.parse_args()

    name = args.name
    email = args.email
    password = args.password

    if not name:
        name = input("Enter admin name: ").strip()
    if not email:
        email = input("Enter admin email: ").strip()
    if not password:
        password = getpass.getpass("Enter admin password (hidden): ").strip()
        confirm = getpass.getpass("Confirm admin password: ").strip()
        if password != confirm:
            print("ERROR: Passwords do not match.")
            sys.exit(1)

    create_admin(name, email, password)


if __name__ == "__main__":
    main()
