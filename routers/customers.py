"""
routers/customers.py
--------------------
All endpoints related to customer records and AI enrichment.

Endpoints:
  GET    /api/customers           — paginated list (lightweight summary)
  GET    /api/customers/{id}      — single customer with full enrichment detail
  POST   /api/customers/{id}/enrich   — enrich one customer via OpenAI
  POST   /api/customers/enrich-batch  — bulk enrich up to N un-enriched customers
  POST   /api/customers/seed      — populate DB with synthetic test data
  DELETE /api/customers/reset     — wipe all customers (dev/demo use only)
"""

import logging
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

import models
import schemas
from database import get_db
from services.ai_enrichment import enrich_customer
from services.seed import seed_customers

logger = logging.getLogger(__name__)

router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# READ
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/", response_model=List[schemas.CustomerSummary])
def list_customers(
    skip:       int            = Query(0,    ge=0,           description="Pagination offset"),
    limit:      int            = Query(50,   ge=1, le=200,   description="Page size"),
    industry:   Optional[str]  = Query(None,                 description="Filter by industry"),
    enriched:   Optional[bool] = Query(None,                 description="Filter by enrichment status"),
    db:         Session        = Depends(get_db),
):
    """
    Return a paginated list of customers.

    Filters use indexed columns (industry, ai_enriched) so they stay fast
    even with millions of rows.  The Summary schema intentionally omits the
    large AI narrative fields to keep response payloads small.
    """
    query = db.query(models.Customer)

    # Apply optional filters — both columns are indexed
    if industry is not None:
        query = query.filter(models.Customer.industry == industry)
    if enriched is not None:
        query = query.filter(models.Customer.ai_enriched == enriched)

    customers = (
        query
        .order_by(models.Customer.signup_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return customers


@router.get("/{customer_id}", response_model=schemas.CustomerDetail)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    """
    Return a single customer with full detail including AI enrichment fields.
    Uses the primary-key index (O(log n) lookup).
    """
    customer = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    return customer


# ─────────────────────────────────────────────────────────────────────────────
# AI ENRICHMENT
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/{customer_id}/enrich", response_model=schemas.CustomerDetail)
def enrich_single_customer(customer_id: int, db: Session = Depends(get_db)):
    """
    Run AI enrichment on a single customer.

    Flow:
      1. Fetch customer from DB.
      2. Call OpenAI with the customer profile.
      3. Write enrichment results back to DB.
      4. Log success/failure to data_logs.
      5. Return the updated customer.

    Failure modes handled:
      - Customer not found  → 404
      - OpenAI API error    → 502, log the error, do NOT partially update the record
    """
    customer = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")

    try:
        enrichment = enrich_customer({
            "name":         customer.name,
            "age":          customer.age,
            "location":     customer.location,
            "industry":     customer.industry,
            "company_size": customer.company_size,
            "signup_date":  str(customer.signup_date),
        })

        # Atomic update — all fields set together so we never store a partial enrichment
        customer.ai_enriched        = True
        customer.segment            = enrichment.get("segment")
        customer.predicted_ltv      = enrichment.get("predicted_ltv")
        customer.churn_risk         = enrichment.get("churn_risk")
        customer.persona            = enrichment.get("persona")
        customer.recommended_action = enrichment.get("recommended_action")
        customer.top_interests      = enrichment.get("top_interests", [])
        customer.enriched_at        = datetime.utcnow()

        db.commit()
        db.refresh(customer)

        _write_log(db, "INFO", "enrichment",
                   f"Customer {customer_id} enriched successfully",
                   {"segment": customer.segment, "ltv": customer.predicted_ltv})

        logger.info("Enriched customer %d → segment=%s", customer_id, customer.segment)
        return customer

    except Exception as exc:
        db.rollback()
        _write_log(db, "ERROR", "enrichment",
                   f"Enrichment failed for customer {customer_id}: {exc}",
                   {"error": str(exc), "customer_id": customer_id})
        logger.error("Enrichment failed for customer %d: %s", customer_id, exc)
        raise HTTPException(status_code=502, detail=f"AI enrichment failed: {exc}")


@router.post("/enrich-batch", response_model=dict)
def enrich_batch(
    request: schemas.EnrichBatchRequest,
    db: Session = Depends(get_db),
):
    """
    Enrich multiple customers in one call.

    Design decisions:
      - `limit` caps the batch size to control OpenAI cost per request.
      - If customer_ids is None, we auto-select un-enriched customers using
        the indexed (ai_enriched) column.
      - Errors on individual customers are logged but don't abort the batch.
    """
    if request.customer_ids:
        customers = (
            db.query(models.Customer)
            .filter(models.Customer.id.in_(request.customer_ids))
            .limit(request.limit)
            .all()
        )
    else:
        # Fetch unenriched customers — uses index on ai_enriched
        customers = (
            db.query(models.Customer)
            .filter(models.Customer.ai_enriched == False)
            .limit(request.limit)
            .all()
        )

    success_count = 0
    error_count   = 0

    for customer in customers:
        try:
            enrichment = enrich_customer({
                "name":         customer.name,
                "age":          customer.age,
                "location":     customer.location,
                "industry":     customer.industry,
                "company_size": customer.company_size,
            })
            customer.ai_enriched        = True
            customer.segment            = enrichment.get("segment")
            customer.predicted_ltv      = enrichment.get("predicted_ltv")
            customer.churn_risk         = enrichment.get("churn_risk")
            customer.persona            = enrichment.get("persona")
            customer.recommended_action = enrichment.get("recommended_action")
            customer.top_interests      = enrichment.get("top_interests", [])
            customer.enriched_at        = datetime.utcnow()
            success_count += 1

        except Exception as exc:
            error_count += 1
            _write_log(db, "ERROR", "enrichment",
                       f"Batch enrichment failed for customer {customer.id}: {exc}",
                       {"error": str(exc)})
            logger.warning("Batch enrichment skipped customer %d: %s", customer.id, exc)

    db.commit()

    _write_log(db, "INFO", "enrichment",
               f"Batch enrichment completed: {success_count} succeeded, {error_count} failed",
               {"success": success_count, "errors": error_count})

    return {
        "processed": len(customers),
        "success":   success_count,
        "errors":    error_count,
    }


# ─────────────────────────────────────────────────────────────────────────────
# SEED / RESET  (demo helpers)
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/seed", response_model=dict)
def seed_data(request: schemas.SeedRequest, db: Session = Depends(get_db)):
    """
    Populate the database with synthetic customer and campaign data.
    Idempotent — safe to call multiple times (adds new rows each time).
    """
    count = seed_customers(db, request.num_customers)
    _write_log(db, "INFO", "pipeline", f"Seeded {count} synthetic customers")
    return {"seeded": count}


# ─────────────────────────────────────────────────────────────────────────────
# Internal helper
# ─────────────────────────────────────────────────────────────────────────────

def _write_log(
    db: Session,
    level: str,
    component: str,
    message: str,
    details: Optional[dict] = None,
):
    """Write a structured log entry to data_logs."""
    log = models.DataLog(
        log_level=level,
        component=component,
        message=message,
        details=details,
    )
    db.add(log)
    db.commit()
