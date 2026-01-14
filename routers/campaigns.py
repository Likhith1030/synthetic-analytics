"""
routers/campaigns.py
--------------------
Endpoints for campaign performance data.

Endpoints:
  GET  /api/campaigns          — list all campaigns with computed KPIs
  GET  /api/campaigns/{id}     — single campaign detail
  POST /api/campaigns/seed     — seed synthetic campaign data
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db
from services.seed import seed_campaigns

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/", response_model=List[schemas.CampaignResponse])
def list_campaigns(
    channel: Optional[str] = Query(None, description="Filter by channel: email, social, search, display"),
    status:  Optional[str] = Query(None, description="Filter by status: active, completed, paused"),
    db:      Session        = Depends(get_db),
):
    """
    Return all campaigns sorted by start date (newest first).

    Both `channel` and `status` are indexed columns so filters are fast.
    KPIs (CTR, CVR, ROAS) are computed in the Pydantic schema layer —
    this keeps the DB schema lean and avoids stale derived values.
    """
    query = db.query(models.Campaign)

    if channel:
        query = query.filter(models.Campaign.channel == channel)
    if status:
        query = query.filter(models.Campaign.status == status)

    campaigns = query.order_by(models.Campaign.start_date.desc()).all()
    return campaigns


@router.get("/{campaign_id}", response_model=schemas.CampaignResponse)
def get_campaign(campaign_id: int, db: Session = Depends(get_db)):
    """Return a single campaign by primary-key lookup."""
    campaign = db.query(models.Campaign).filter(models.Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail=f"Campaign {campaign_id} not found")
    return campaign


@router.post("/seed", response_model=dict)
def seed_campaign_data(request: schemas.SeedRequest, db: Session = Depends(get_db)):
    """Seed synthetic campaign records for demo purposes."""
    count = seed_campaigns(db, request.num_campaigns)
    logger.info("Seeded %d campaigns", count)
    return {"seeded": count}
