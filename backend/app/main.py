"""
Project SANJOG — FastAPI Application Entry Point
Configures CORS, lifespan events, and includes all routers.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import create_tables, dispose_engine
from app.redis_client import init_redis, close_redis
from app.chroma_client import init_chroma

settings = get_settings()

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("sanjog")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown hooks."""
    # --- Startup ---
    logger.info("🚀 Starting Project SANJOG...")

    # Initialize database tables
    logger.info("📦 Initializing PostgreSQL database tables...")
    await create_tables()

    # Initialize Redis
    logger.info("🔴 Connecting to Redis...")
    await init_redis()

    # Initialize ChromaDB
    logger.info("🎨 Connecting to ChromaDB...")
    try:
        init_chroma()
        logger.info("✅ ChromaDB connected and collections initialized")
    except Exception as e:
        logger.warning(f"⚠️ ChromaDB connection failed (non-fatal): {e}")

    logger.info("✅ Project SANJOG is ready!")

    yield

    # --- Shutdown ---
    logger.info("🛑 Shutting down Project SANJOG...")
    await close_redis()
    await dispose_engine()
    logger.info("👋 Goodbye!")


# Create the FastAPI application
app = FastAPI(
    title="Project SANJOG — Agentic Banking Platform",
    description=(
        "Multi-agent AI banking system for SBI Hackathon @ GFF 2026. "
        "4 specialized agents (Acquisition, Voice Banking, Insight & Sales, Retention) "
        "orchestrated via LangGraph with a Security/Guardrail agent."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Health Check ---
@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint for monitoring and load balancers."""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": "0.1.0",
    }


# --- Include Routers ---
from app.auth.router import router as auth_router
from app.routers.admin import router as admin_router
from app.routers.voice import router as voice_router
from app.routers.internal import router as internal_router

app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(admin_router, prefix="/admin", tags=["Admin"])
app.include_router(voice_router, prefix="/voice", tags=["Voice Banking"])
app.include_router(internal_router, prefix="/internal", tags=["Internal"])
