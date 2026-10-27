"""
FastAPI Main Application Entrypoint
===================================
Exposes REST endpoints, registers routers, security headers middleware,
health/readiness probes, and lifecycle management.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import text

from app.api import api_router
from app.core.config import settings
from app.database.database import SessionLocal
from app.services.blockchain_service import blockchain_service
from app.services.blockchain_worker import blockchain_worker
from app.core.logging_middleware import StructuredLoggingMiddleware
from app.core.metrics import get_prometheus_metrics


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforces essential HTTP security headers across all responses."""
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Enforce production security invariants at startup
    settings.validate_production_invariants()

    # 2. Start background blockchain worker
    blockchain_worker.start()

    yield

    # 3. Shutdown worker cleanly
    blockchain_worker.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Production-grade API for microfinance fraud detection, ML explainability, and blockchain audit verification.",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Observability and Security Middlewares
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(StructuredLoggingMiddleware)

# CORS setup configured from environment settings with strict credential safety
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/")
def read_root():
    return {
        "status": "online",
        "message": "Microfinance Fraud Detection API is running",
        "version": "2.0.0",
        "environment": settings.ENVIRONMENT,
        "docs": "/docs",
    }


# --- HEALTH & READINESS PROBES (REQUIREMENT 6) ---

@app.get("/health", summary="Liveness probe")
def liveness_probe():
    """Returns basic liveness status indicating process is alive and accepting traffic."""
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "2.0.0",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/ready", summary="Readiness probe")
def readiness_probe():
    """
    Validates readiness across all critical subsystems:
    1. PostgreSQL database connectivity.
    2. Blockchain EVM node connection and contract loading.
    3. Machine Learning model files.
    """
    components = {}
    is_ready = True

    # 1. Database check
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        components["database"] = {"status": "ok"}
    except Exception as e:
        components["database"] = {"status": "error", "detail": str(e)}
        is_ready = False

    # 2. Blockchain check
    try:
        bc_conn = blockchain_service.is_connected()
        contract_loaded = bool(blockchain_service.get_contract())
        chain_id = blockchain_service.get_chain_id()
        if bc_conn and contract_loaded:
            components["blockchain"] = {
                "status": "ok",
                "chain_id": chain_id,
                "contract": blockchain_service.get_contract_address(),
            }
        else:
            components["blockchain"] = {
                "status": "degraded" if bc_conn else "offline",
                "connected": bc_conn,
                "contract_loaded": contract_loaded,
            }
            # Local dev without chain can be degraded; in production it is an error
            if settings.ENVIRONMENT == "production":
                is_ready = False
    except Exception as e:
        components["blockchain"] = {"status": "error", "detail": str(e)}
        if settings.ENVIRONMENT == "production":
            is_ready = False

    # 3. ML Model check
    ml_model_path = Path(PROJECT_ROOT) / "ml" / "models" / "fraud_model.pkl"
    anomaly_model_path = Path(PROJECT_ROOT) / "ml" / "models" / "anomaly_model.pkl"
    if ml_model_path.exists() and anomaly_model_path.exists():
        components["ml_models"] = {"status": "ok", "version": "fraud-model-v2"}
    else:
        components["ml_models"] = {"status": "missing_models"}
        is_ready = False

    http_status = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=http_status,
        content={
            "ready": is_ready,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "components": components,
        },
    )


# --- PROMETHEUS METRICS (OBSERVABILITY) ---

@app.get("/metrics", summary="Prometheus telemetry metrics")
def prometheus_metrics():
    """Exposes real-time Prometheus metrics for scrapers (Grafana / Prometheus)."""
    data, content_type = get_prometheus_metrics()
    return Response(content=data, media_type=content_type)

