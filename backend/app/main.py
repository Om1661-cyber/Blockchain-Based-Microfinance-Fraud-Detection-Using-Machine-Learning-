"""
FastAPI Main Application Entrypoint
Exposes REST endpoints, registers routers, and sets up middleware.
"""

from contextlib import asynccontextmanager
import os
import sys

# Ensure project root is in sys.path so ml and other root modules can be imported
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import api_router
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Enforce production security invariants at startup
    settings.validate_production_invariants()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="API for microfinance loan application evaluation, ML fraud detection, and blockchain audit verification.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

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
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT,
        "docs": "/docs",
    }
