"""
Locust Performance & Load Testing Suite
======================================
Simulates concurrent production traffic against JanSeva Microfinance platform:
1. Borrower loan application submissions, ML scoring, and status queries.
2. Underwriter / Loan Officer queue polling, detail inspection, and review approvals.
3. Auditor / Regulator immutable audit trail streaming and on-chain verification.

Usage:
    locust -f tests/load/locustfile.py --headless -u 50 -r 10 --run-time 60s --host http://localhost:8000
    or using the interactive Locust web interface:
    locust -f tests/load/locustfile.py --host http://localhost:8000
"""

import json
import random
from locust import HttpUser, task, between, events


class JanSevaBorrowerUser(HttpUser):
    wait_time = between(1, 3)
    token = None
    user_id = None

    def on_start(self):
        # Authenticate borrower
        res = self.client.post("/api/auth/login", data={
            "username": "borrower@janseva.org",
            "password": "BorrowerPass123!"
        })
        if res.status_code == 200:
            data = res.json()
            self.token = data.get("access_token")
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            self.headers = {}

    @task(3)
    def view_loans(self):
        """Borrower checks active loan list."""
        if not self.token:
            return
        self.client.get("/api/loans", headers=self.headers, name="Borrower: List Loans")

    @task(1)
    def submit_loan_application(self):
        """Borrower applies for a microfinance loan with server-derived risk profiling."""
        if not self.token:
            return
        payload = {
            "loan_amount": random.choice([15000.0, 25000.0, 40000.0, 50000.0]),
            "loan_tenure_months": random.choice([6, 12, 18, 24]),
            "loan_purpose": random.choice(["Agricultural Equipment", "Livestock", "Small Retail Shop", "Handicrafts"]),
            "annual_income": random.choice([120000.0, 180000.0, 240000.0]),
            "employment_type": "Self-Employed",
            "age": random.randint(22, 55),
        }
        res = self.client.post(
            "/api/loans",
            json=payload,
            headers=self.headers,
            name="Borrower: Submit Application (with ML Scoring)"
        )
        if res.status_code == 201:
            loan_id = res.json().get("id")
            if loan_id:
                # Immediately check details
                self.client.get(f"/api/loans/{loan_id}", headers=self.headers, name="Borrower: Read Loan Details")


class JanSevaOfficerUser(HttpUser):
    wait_time = between(1, 2)
    token = None

    def on_start(self):
        # Authenticate loan officer
        res = self.client.post("/api/auth/login", data={
            "username": "officer@janseva.org",
            "password": "OfficerPass123!"
        })
        if res.status_code == 200:
            data = res.json()
            self.token = data.get("access_token")
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            self.headers = {}

    @task(4)
    def fetch_reviewer_queue(self):
        """Loan officer fetches pending underwriter queue."""
        if not self.token:
            return
        self.client.get("/api/loans?status=MANUAL_REVIEW", headers=self.headers, name="Officer: Fetch Reviewer Queue")

    @task(2)
    def check_borrower_registry(self):
        """Officer inspects cross-institution identity registry on-chain."""
        if not self.token:
            return
        self.client.get("/api/blockchain/borrower-check/1", headers=self.headers, name="Officer: Cross-Institution Check")


class JanSevaAuditorUser(HttpUser):
    wait_time = between(2, 4)
    token = None

    def on_start(self):
        # Authenticate auditor
        res = self.client.post("/api/auth/login", data={
            "username": "auditor@janseva.org",
            "password": "AuditorPass123!"
        })
        if res.status_code == 200:
            data = res.json()
            self.token = data.get("access_token")
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            self.headers = {}

    @task(3)
    def stream_audit_logs(self):
        """Auditor inspects tamper-proof audit trail."""
        if not self.token:
            return
        self.client.get("/api/audit/logs?limit=50", headers=self.headers, name="Auditor: Stream Audit Logs")

    @task(2)
    def verify_loan_integrity(self):
        """Auditor cryptographically verifies off-chain state vs on-chain hash."""
        if not self.token:
            return
        self.client.get("/api/blockchain/verify/235", headers=self.headers, name="Auditor: Cryptographic On-Chain Audit")

    @task(1)
    def inspect_metrics(self):
        """Monitoring probe scrapes Prometheus metrics."""
        self.client.get("/metrics", headers=self.headers, name="Auditor: Prometheus Metrics Scrape")
