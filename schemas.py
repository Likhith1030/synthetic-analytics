"""
schemas.py
----------
Pydantic v2 schemas that define the shape of every API request and response.

WHY SEPARATE SCHEMAS FROM MODELS:
  - ORM models describe the database structure.
  - Pydantic schemas describe the API contract.
  - Keeping them separate lets us:
      • Expose only the fields that callers need (prevents over-fetching).
      • Validate incoming data before it touches the DB.
      • Version the API without changing the DB schema.

RESPONSE SIZE STRATEGY:
  - List endpoints use "Summary" schemas (fewer fields).
  - Detail endpoints use "Detail" schemas (all fields including AI enrichment).
  - Computed metrics (CTR, CVR, ROAS) are calculated in the schema validator,
    not stored in the DB, to avoid data inconsistency.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, field_validator, model_validator


# ─────────────────────────────────────────────────────────────────────────────
# Customer schemas
# ─────────────────────────────────────────────────────────────────────────────

class CustomerCreate(BaseModel):
    """Payload for creating a new customer record."""
    name:         str
    email:        str
    age:          Optional[int]  = None
    location:     Optional[str]  = None
    industry:     Optional[str]  = None
    company_size: Optional[str]  = None


class CustomerSummary(BaseModel):
    """
    Lightweight view — returned in paginated list endpoints.
    Omits heavy AI enrichment text to keep list responses small.
    """
    id:            int
    name:          str
    email:         str
    location:      Optional[str]
    industry:      Optional[str]
    company_size:  Optional[str]
    ai_enriched:   bool
    segment:       Optional[str]
    predicted_ltv: Optional[float]
    churn_risk:    Optional[float]
    signup_date:   Optional[datetime]

    model_config = {"from_attributes": True}


class CustomerDetail(CustomerSummary):
    """
    Full view — returned on single-record GET.
    Includes all AI enrichment narrative fields.
    """
    age:                Optional[int]
    persona:            Optional[str]
    recommended_action: Optional[str]
    top_interests:      Optional[List[str]]
    enriched_at:        Optional[datetime]

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────────────────
# Campaign schemas
# ─────────────────────────────────────────────────────────────────────────────

class CampaignResponse(BaseModel):
    """
    Campaign response with computed KPIs.

    KPIs are calculated here (not stored in DB) to ensure they always
    reflect the current raw metric values without a separate update step.
    """
    id:          int
    name:        str
    channel:     str
    status:      str
    budget:      float
    impressions: int
    clicks:      int
    conversions: int
    revenue:     float
    start_date:  Optional[datetime] = None
    end_date:    Optional[datetime] = None

    # Computed KPIs — derived fields, not stored in DB
    ctr:  float = 0.0   # Click-Through Rate   = clicks / impressions
    cvr:  float = 0.0   # Conversion Rate      = conversions / clicks
    roas: float = 0.0   # Return on Ad Spend   = revenue / budget

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def compute_kpis(self) -> "CampaignResponse":
        """Calculate derived KPIs after the model is populated."""
        self.ctr  = round(self.clicks      / self.impressions, 4) if self.impressions > 0 else 0.0
        self.cvr  = round(self.conversions / self.clicks,      4) if self.clicks      > 0 else 0.0
        self.roas = round(self.revenue     / self.budget,      4) if self.budget      > 0 else 0.0
        return self


# ─────────────────────────────────────────────────────────────────────────────
# Data log schemas
# ─────────────────────────────────────────────────────────────────────────────

class DataLogResponse(BaseModel):
    id:        int
    timestamp: datetime
    log_level: str
    component: str
    message:   str
    details:   Optional[dict]
    resolved:  bool

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────────────────
# Analytics schemas
# ─────────────────────────────────────────────────────────────────────────────

class AnalyticsSummary(BaseModel):
    """Top-level KPIs shown on the dashboard header."""
    total_customers:    int
    enriched_customers: int
    enrichment_rate:    float   # 0.0 – 1.0
    avg_predicted_ltv:  float
    avg_churn_risk:     float
    active_campaigns:   int
    total_revenue:      float
    total_conversions:  int


class SegmentBreakdown(BaseModel):
    """One row in the customer-segments pie chart data."""
    segment: str
    count:   int


class CampaignTrend(BaseModel):
    """One data point in the campaign performance time-series chart."""
    name:        str
    channel:     str
    impressions: int
    clicks:      int
    conversions: int
    revenue:     float
    ctr:         float


# ─────────────────────────────────────────────────────────────────────────────
# Action schemas
# ─────────────────────────────────────────────────────────────────────────────

class EnrichBatchRequest(BaseModel):
    """
    Request body for batch enrichment.
    Pass specific IDs, or leave empty to enrich ALL un-enriched customers.
    """
    customer_ids: Optional[List[int]] = None
    limit:        int = 50             # max customers to enrich per call (cost control)


class SeedRequest(BaseModel):
    """Request body for seeding synthetic data."""
    num_customers: int = 50
    num_campaigns: int = 10
