"""
models.py
---------
SQLAlchemy ORM models.  Every table has carefully chosen indexes:

  WHY INDEXES MATTER:
  - Without an index, SQLite/Postgres scans every row (O(n)).
  - With a B-tree index on a column, lookups become O(log n).
  - We index columns that appear in WHERE clauses, ORDER BY, or JOIN keys.

  WHAT WE INDEX:
  Customer:
    - email        → unique lookups ("find customer by email")
    - industry     → filter queries ("show me all SaaS customers")
    - ai_enriched  → frequent filter ("fetch all un-enriched customers for batch job")
    - signup_date  → time-range queries and sorting
    - Composite (industry, ai_enriched) → "get unenriched SaaS customers" in one index scan

  Campaign:
    - channel      → filter ("show only email campaigns")
    - status       → filter ("active campaigns only")
    - start_date   → time-range queries

  DataLog:
    - log_level    → filter ("show only ERROR logs")
    - component    → filter by pipeline component
    - resolved     → filter unresolved issues
    - timestamp    → chronological ordering
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Float, Boolean,
    DateTime, JSON, Text, Index, UniqueConstraint,
)
from sqlalchemy.sql import func
from database import Base


class Customer(Base):
    __tablename__ = "customers"

    # ── Primary key ──────────────────────────────────────────────────────────
    id = Column(Integer, primary_key=True, index=True)

    # ── Core profile ─────────────────────────────────────────────────────────
    name         = Column(String(100), nullable=False)
    email        = Column(String(150), unique=True, index=True, nullable=False)
    age          = Column(Integer)
    location     = Column(String(100), index=True)   # city/country — used in geo segments
    industry     = Column(String(100), index=True)   # "SaaS", "FinTech", "Healthcare"
    company_size = Column(String(20))                # "1-10", "11-50", "51-200", "201-1000", "1000+"
    signup_date  = Column(DateTime, default=func.now(), index=True)

    # ── AI Enrichment ────────────────────────────────────────────────────────
    # These fields are NULL until the enrichment job runs.
    # ai_enriched acts as a cheap boolean flag so we can batch-query
    # unenriched customers without inspecting JSON columns.
    ai_enriched        = Column(Boolean, default=False, index=True)
    segment            = Column(String(50), index=True)  # "High Value" | "At Risk" | "Growth Potential" | "Dormant" | "New Lead"
    predicted_ltv      = Column(Float)                   # lifetime value in USD
    churn_risk         = Column(Float)                   # 0.0 (no risk) → 1.0 (certain churn)
    persona            = Column(String(100))             # short label, e.g. "Cost-Conscious Startup"
    recommended_action = Column(String(300))             # one-sentence next step for sales/CS
    top_interests      = Column(JSON)                    # ["automation", "analytics", "compliance"]
    enriched_at        = Column(DateTime)

    # ── Composite index ───────────────────────────────────────────────────────
    # Covers the common query: WHERE industry = ? AND ai_enriched = ?
    # Without this, SQLite would have to intersect two separate index scans.
    __table_args__ = (
        Index("ix_customers_industry_enriched", "industry", "ai_enriched"),
    )

    def __repr__(self):
        return f"<Customer id={self.id} email={self.email} enriched={self.ai_enriched}>"


class Campaign(Base):
    __tablename__ = "campaigns"

    # ── Primary key ──────────────────────────────────────────────────────────
    id = Column(Integer, primary_key=True, index=True)

    # ── Campaign metadata ────────────────────────────────────────────────────
    name       = Column(String(200), nullable=False)
    channel    = Column(String(50), index=True)           # "email" | "social" | "search" | "display"
    status     = Column(String(20), default="active", index=True)  # "active" | "completed" | "paused"
    start_date = Column(DateTime, index=True)
    end_date   = Column(DateTime)
    budget     = Column(Float, default=0.0)

    # ── Performance metrics (updated by ingestion pipeline) ──────────────────
    impressions = Column(Integer, default=0)
    clicks      = Column(Integer, default=0)
    conversions = Column(Integer, default=0)
    revenue     = Column(Float, default=0.0)

    created_at = Column(DateTime, default=func.now())

    def __repr__(self):
        return f"<Campaign id={self.id} name={self.name} channel={self.channel}>"


class DataLog(Base):
    """
    Structured log entries written by the data pipeline and enrichment service.

    Instead of only reading flat log files, we persist structured logs to the DB
    so the dashboard can surface data-quality issues, filter by severity, and
    track resolution status — all with indexed queries.
    """
    __tablename__ = "data_logs"

    id        = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=func.now(), index=True)

    # ── Classification ────────────────────────────────────────────────────────
    log_level = Column(String(10), index=True)   # "INFO" | "WARNING" | "ERROR"
    component = Column(String(50), index=True)   # "enrichment" | "pipeline" | "api" | "query"

    # ── Content ───────────────────────────────────────────────────────────────
    message = Column(Text, nullable=False)
    details = Column(JSON)   # optional: stack trace dict, row counts, latency, etc.

    # ── Triage ────────────────────────────────────────────────────────────────
    resolved = Column(Boolean, default=False, index=True)

    def __repr__(self):
        return f"<DataLog id={self.id} level={self.log_level} component={self.component}>"
