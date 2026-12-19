"""
backend/app/main.py
-------------------
Main FastAPI application entrypoint for BIMBA AI 2.0.
Handles lifespan events (connecting to MongoDB and creating database indexes),
enables CORS middleware for frontend communication, and mounts API v1 routes.
"""
import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.db import mongodb as mongodb_module
from app.db.mongodb import connect_to_mongo, close_mongo_connection, get_database
from app.db.indexes import create_indexes
from app.api.v1.router import api_router
from app.api.v1.endpoints.admin import router as admin_router
from app.api.v1.endpoints.admin_intelligence import router as admin_intelligence_router
from app.api.v1.endpoints.admin_management import router as admin_management_router
from app.api.v1.endpoints.admin_system import router as admin_system_router, public_router as platform_public_router
from app.api.v1.endpoints.auth import ensure_test_placement_officer_account, ensure_test_user_account
from app.services.ai_service import ai_gateway
from app.api.v1.endpoints.applications import router as applications_router
from app.api.v1.endpoints.placement import router as placement_router
from app.api.v1.endpoints.placement_analytics import router as placement_analytics_router
from app.api.v1.endpoints.placement_announcements import officer_router as placement_announcements_officer_router
from app.api.v1.endpoints.placement_announcements import student_router as student_announcements_router
from app.api.v1.endpoints.placement_drives import router as placement_drives_router
from app.api.v1.endpoints.placement_interviews import router as placement_interviews_router
from app.api.v1.endpoints import placement_settings as placement_settings_ep

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    Runs on startup to initialize database connection and create indexes.
    Runs on shutdown to safely release connection pool.
    """
    async def _persist_ai_event(event: dict) -> None:
        if mongodb_module._db is not None:
            await mongodb_module._db.ai_request_logs.insert_one(dict(event))

    ai_gateway.set_event_sink(_persist_ai_event)

    logger.info("🚀 Starting BIMBA AI Backend...")
    try:
        await connect_to_mongo()
        if mongodb_module._db is not None:
            await create_indexes(mongodb_module._db)
            await ensure_test_user_account(mongodb_module._db)
            await ensure_test_placement_officer_account(mongodb_module._db)
    except Exception as exc:
        logger.error("⚠️ Startup database connection warning: %s", exc)
        logger.warning("Backend started with database offline. Please verify MONGODB_URL in backend/.env.")

    yield

    logger.info("🛑 Shutting down BIMBA AI Backend...")
    await close_mongo_connection()


app = FastAPI(
    title="BIMBA AI API",
    description="AI-Powered Career Architecture, Resume Engineering & Placement Automation Platform API",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS Middleware Configuration ──
# Allows requests from Vite development servers and production domains
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
] + settings.CORS_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_timing_middleware(request: Request, call_next):
    """Attach HTTP security headers and request processing latency header."""
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.exception_handler(Exception)
async def global_unhandled_exception_handler(request: Request, exc: Exception):
    """Prevent accidental stack trace or secret leakage on unexpected server errors."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please retry."},
    )


# ── Health Check Endpoints ──
@app.get("/", tags=["System"])
async def root():
    return {
        "app": settings.APP_NAME,
        "version": "2.0.0",
        "status": "online",
        "documentation": "/docs",
    }


def _has_real_key(val: str) -> bool:
    cleaned = (val or "").strip().lower()
    return bool(cleaned) and not cleaned.startswith("your-") and cleaned not in {"changeme", "none", "null"}


@app.get("/health", tags=["System"])
@app.get("/api/v1/health", tags=["System"])
async def health_check(db: AsyncIOMotorDatabase = Depends(get_database)):
    """Health check endpoint verifying database ping connectivity and service readiness (booleans only)."""
    try:
        await db.command("ping")
        db_status = "connected"
    except Exception:
        db_status = "unreachable"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "database": db_status,
        "database_name": settings.DATABASE_NAME,
        "services": {
            "ai_gemini": _has_real_key(settings.GEMINI_API_KEY),
            "ai_groq": _has_real_key(settings.GROQ_API_KEY),
            "ai_openrouter": _has_real_key(settings.OPENROUTER_API_KEY),
            "cloudinary": _has_real_key(settings.CLOUDINARY_CLOUD_NAME) and _has_real_key(settings.CLOUDINARY_API_KEY),
            "jobs_jsearch": _has_real_key(settings.RAPIDAPI_KEY),
            "jobs_adzuna": _has_real_key(settings.ADZUNA_APP_ID) and _has_real_key(settings.ADZUNA_APP_KEY),
        },
    }


# ── Mount API v1 Routers & Direct Placement / Applications Routers ──
app.include_router(api_router)
app.include_router(admin_router, prefix="/api")
app.include_router(admin_management_router, prefix="/api")
app.include_router(admin_intelligence_router, prefix="/api")
app.include_router(admin_system_router, prefix="/api")
app.include_router(platform_public_router, prefix="/api")
app.include_router(applications_router, prefix="/api")
app.include_router(placement_settings_ep.users_router, prefix="/api")
app.include_router(placement_settings_ep.roles_router, prefix="/api")
app.include_router(placement_settings_ep.permissions_router, prefix="/api")
app.include_router(placement_settings_ep.departments_router, prefix="/api")
app.include_router(placement_settings_ep.academic_years_router, prefix="/api")
app.include_router(placement_settings_ep.audit_logs_router, prefix="/api")
app.include_router(placement_settings_ep.settings_router, prefix="/api")
app.include_router(placement_announcements_officer_router, prefix="/api")
app.include_router(student_announcements_router, prefix="/api")
app.include_router(placement_analytics_router, prefix="/api")
app.include_router(placement_interviews_router, prefix="/api")
app.include_router(placement_drives_router, prefix="/api")
app.include_router(placement_router, prefix="/api")
