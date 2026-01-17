"""
main.py
-------
FastAPI application entry point.

Architecture overview:
  ┌─────────────────────────────────────────────────────────────┐
  │  React Frontend  (static/index.html served at GET /)        │
  └────────────────────────┬────────────────────────────────────┘
                           │  HTTP / JSON
  ┌────────────────────────▼────────────────────────────────────┐
  │  FastAPI App  (this file)                                   │
  │   ├── /api/customers   → routers/customers.py               │
  │   ├── /api/campaigns   → routers/campaigns.py               │
  │   └── /api/analytics   → routers/analytics.py               │
  └────────────────────────┬────────────────────────────────────┘
                           │  SQLAlchemy ORM
  ┌────────────────────────▼────────────────────────────────────┐
  │  SQLite (dev) / PostgreSQL (prod)   analytics.db            │
  └─────────────────────────────────────────────────────────────┘

Run with:
    uvicorn main:app --reload --port 8000
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import models
from database import engine
from routers import analytics, campaigns, customers

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan (startup / shutdown hooks) ─────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs once at startup before the first request.
    create_all() is idempotent — safe to call on every restart.
    In production you'd use Alembic migrations instead.
    """
    logger.info("Starting up — creating database tables if they don't exist…")
    models.Base.metadata.create_all(bind=engine)
    logger.info("Database ready.")
    yield
    logger.info("Shutting down.")


# ── App factory ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Synthetic Analytics API",
    description=(
        "AI-powered customer data enrichment and campaign analytics platform. "
        "Customers are enriched with OpenAI-generated insights: segment, predicted LTV, "
        "churn risk, persona, and recommended actions."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────────────
# Allow all origins in development.  Tighten this in production:
#   allow_origins=["https://yourdomain.com"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────────────
app.include_router(customers.router,  prefix="/api/customers",  tags=["Customers"])
app.include_router(campaigns.router,  prefix="/api/campaigns",  tags=["Campaigns"])
app.include_router(analytics.router,  prefix="/api/analytics",  tags=["Analytics"])

# ── Static files (React frontend) ────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")


# ── Root ─────────────────────────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
def serve_dashboard():
    """Serves the React SPA dashboard."""
    return FileResponse("static/index.html")


@app.get("/health", tags=["System"])
def health_check():
    """Quick liveness probe — useful for container orchestrators."""
    return {"status": "healthy", "version": "1.0.0"}
