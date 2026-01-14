"""
routers/analytics.py
--------------------
Aggregated analytics endpoints that power the dashboard charts and KPI cards.

Endpoints:
  GET /api/analytics/summary           — overall platform KPIs
  GET /api/analytics/segments          — customer segment breakdown (pie chart data)
  GET /api/analytics/campaign-trends   — per-campaign performance (bar/line chart data)
  GET /api/analytics/logs              — recent data quality logs
  GET /api/analytics/logs/stats        — log level counts

NOTE ON QUERY DESIGN:
  We use SQLAlchemy's aggregation functions (func.count, func.avg, func.sum)
  rather than fetching all rows and aggregating in Python.  This pushes the
  computation to the DB engine, which is orders of magnitude faster for large
  datasets and avoids loading thousands of objects into memory.
"""

import logging
from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db

logger = logging.getLogger(__name__)
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Summary KPIs
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/summary", response_model=schemas.AnalyticsSummary)
def get_summary(db: Session = Depends(get_db)):
    """
    Aggregate KPIs for the dashboard header cards.

    All values come from a small number of indexed aggregate queries — not
    from loading full result sets.
    """
    total_customers    = db.query(func.count(models.Customer.id)).scalar() or 0
    enriched_customers = db.query(func.count(models.Customer.id)).filter(
        models.Customer.ai_enriched == True
    ).scalar() or 0

    enrichment_rate = round(enriched_customers / total_customers, 4) if total_customers > 0 else 0.0

    # AVG on indexed numeric columns
    avg_ltv        = db.query(func.avg(models.Customer.predicted_ltv)).scalar() or 0.0
    avg_churn_risk = db.query(func.avg(models.Customer.churn_risk)).scalar()    or 0.0

    active_campaigns  = db.query(func.count(models.Campaign.id)).filter(
        models.Campaign.status == "active"
    ).scalar() or 0

    total_revenue     = db.query(func.sum(models.Campaign.revenue)).scalar()     or 0.0
    total_conversions = db.query(func.sum(models.Campaign.conversions)).scalar() or 0

    return schemas.AnalyticsSummary(
        total_customers=total_customers,
        enriched_customers=enriched_customers,
        enrichment_rate=enrichment_rate,
        avg_predicted_ltv=round(avg_ltv, 2),
        avg_churn_risk=round(avg_churn_risk, 3),
        active_campaigns=active_campaigns,
        total_revenue=round(total_revenue, 2),
        total_conversions=int(total_conversions),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Customer segment breakdown
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/segments", response_model=List[schemas.SegmentBreakdown])
def get_segment_breakdown(db: Session = Depends(get_db)):
    """
    GROUP BY segment — powers the pie chart on the dashboard.

    The `segment` column is indexed, so GROUP BY is fast.
    Rows where segment IS NULL (un-enriched) are excluded.
    """
    rows = (
        db.query(models.Customer.segment, func.count(models.Customer.id).label("count"))
        .filter(models.Customer.segment.isnot(None))
        .group_by(models.Customer.segment)
        .order_by(func.count(models.Customer.id).desc())
        .all()
    )
    return [schemas.SegmentBreakdown(segment=row.segment, count=row.count) for row in rows]


# ─────────────────────────────────────────────────────────────────────────────
# Campaign performance trends
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/campaign-trends", response_model=List[schemas.CampaignTrend])
def get_campaign_trends(
    limit: int = Query(20, ge=1, le=100, description="Number of campaigns to return"),
    db: Session = Depends(get_db),
):
    """
    Return per-campaign performance data for the bar/line chart.

    Sorted by revenue descending so the most impactful campaigns appear first.
    Includes computed CTR for each campaign.
    """
    campaigns = (
        db.query(models.Campaign)
        .order_by(models.Campaign.revenue.desc())
        .limit(limit)
        .all()
    )

    result = []
    for c in campaigns:
        ctr = round(c.clicks / c.impressions, 4) if c.impressions > 0 else 0.0
        result.append(schemas.CampaignTrend(
            name=c.name,
            channel=c.channel,
            impressions=c.impressions,
            clicks=c.clicks,
            conversions=c.conversions,
            revenue=c.revenue,
            ctr=ctr,
        ))
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Data quality logs
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/logs", response_model=List[schemas.DataLogResponse])
def get_logs(
    level:    str  = Query("",    description="Filter by level: INFO, WARNING, ERROR"),
    resolved: bool = Query(False, description="Include only resolved logs"),
    limit:    int  = Query(50,    ge=1, le=500),
    db:       Session = Depends(get_db),
):
    """
    Fetch recent structured log entries.

    Useful for debugging data inconsistencies in the pipeline.
    Filtered columns (log_level, resolved) are indexed.
    """
    query = db.query(models.DataLog).order_by(models.DataLog.timestamp.desc())

    if level:
        query = query.filter(models.DataLog.log_level == level.upper())
    if resolved:
        query = query.filter(models.DataLog.resolved == True)

    return query.limit(limit).all()


@router.get("/logs/stats", response_model=dict)
def get_log_stats(db: Session = Depends(get_db)):
    """Count logs by level — powers the log severity badges on the dashboard."""
    rows = (
        db.query(models.DataLog.log_level, func.count(models.DataLog.id).label("count"))
        .group_by(models.DataLog.log_level)
        .all()
    )
    stats = {row.log_level: row.count for row in rows}
    # Ensure all levels are present even if count is zero
    return {
        "INFO":    stats.get("INFO",    0),
        "WARNING": stats.get("WARNING", 0),
        "ERROR":   stats.get("ERROR",   0),
    }
