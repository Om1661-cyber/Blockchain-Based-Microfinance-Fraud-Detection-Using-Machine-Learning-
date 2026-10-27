"""
Prometheus Metrics & Observability Collector
============================================
Collects application telemetry:
- Request latencies and HTTP status codes
- Blockchain outbox queue depths
- Blockchain block sync lag
- ML fraud risk prediction counts
"""

import time
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from sqlalchemy import func
from app.database.database import SessionLocal
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus
from app.models.fraud_prediction import FraudPrediction

# 1. HTTP Metrics
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests processed by endpoint and status code",
    ["method", "endpoint", "status_code"],
)

REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

# 2. Blockchain Metrics
OUTBOX_QUEUE_DEPTH = Gauge(
    "blockchain_outbox_queue_depth",
    "Current number of blockchain outbox items by status",
    ["status"],
)

RECONCILIATION_SYNC_LAG = Gauge(
    "blockchain_reconciliation_lag_blocks",
    "Difference between latest chain block and last reconciled block",
)

# 3. ML Risk Metrics
ML_PREDICTIONS_COUNT = Counter(
    "ml_fraud_predictions_total",
    "Total machine learning fraud scoring inferences by risk tier",
    ["risk_tier"],
)


def update_system_gauges():
    """Queries database to update real-time queue depth gauges."""
    db = SessionLocal()
    try:
        # Outbox items by status
        for st in (OutboxStatus.PENDING, OutboxStatus.SUBMITTED, OutboxStatus.CONFIRMED, OutboxStatus.FAILED):
            cnt = db.query(func.count(BlockchainOutbox.id)).filter(BlockchainOutbox.status == st).scalar() or 0
            OUTBOX_QUEUE_DEPTH.labels(status=st.value).set(cnt)
    except Exception:
        pass
    finally:
        db.close()


def get_prometheus_metrics():
    """Updates dynamic gauges and returns formatted metrics response."""
    update_system_gauges()
    return generate_latest(), CONTENT_TYPE_LATEST
