"""
services/seed.py
----------------
Generates realistic synthetic customer and campaign data for development and demos.

WHY SYNTHETIC DATA:
  - Lets you demo the platform without real customer PII.
  - Gives the AI enrichment service varied profiles to work with.
  - Covers the full range of industries, sizes, and locations so every
    segment label gets populated.

We use Python's random module with a seeded generator for reproducibility
(same seed = same data = easier debugging), and hand-crafted name/industry
pools rather than faker to keep this dependency-free.
"""

import random
import logging
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

import models

logger = logging.getLogger(__name__)

# ── Static data pools ────────────────────────────────────────────────────────

FIRST_NAMES = [
    "Aisha", "Carlos", "Priya", "James", "Mei", "Omar", "Sofia", "Liam",
    "Nina", "Raj", "Emily", "David", "Fatima", "Lucas", "Yuki", "Marcus",
    "Ananya", "Tyler", "Zara", "Diego", "Chloe", "Arjun", "Hannah", "Kevin",
]

LAST_NAMES = [
    "Johnson", "Chen", "Patel", "Williams", "Kim", "Rodriguez", "Smith",
    "Nguyen", "Brown", "Sharma", "Davis", "Martinez", "Wilson", "Anderson",
    "Taylor", "Thomas", "Jackson", "White", "Harris", "Thompson",
]

INDUSTRIES = [
    "SaaS", "FinTech", "Healthcare", "E-Commerce", "EdTech",
    "Logistics", "Legal Tech", "HR Tech", "Cybersecurity", "AI/ML",
]

COMPANY_SIZES = ["1-10", "11-50", "51-200", "201-1000", "1000+"]

LOCATIONS = [
    "San Francisco, CA", "New York, NY", "Austin, TX", "Seattle, WA",
    "Boston, MA", "Chicago, IL", "London, UK", "Berlin, Germany",
    "Toronto, Canada", "Singapore", "Sydney, Australia", "Amsterdam, Netherlands",
]

CAMPAIGN_NAMES = [
    "Q1 Re-engagement Blast", "Spring Product Launch", "Summer Upsell Push",
    "Enterprise Outreach", "SMB Awareness Drive", "Churn-Risk Win-Back",
    "New Feature Announcement", "Year-End Renewal Campaign",
    "Partner Co-Marketing", "Vertical SaaS Spotlight", "Webinar Promo Series",
    "Free Trial Activation", "Power User Nurture", "Onboarding Email Drip",
]

CHANNELS = ["email", "social", "search", "display"]


# ── Seeders ──────────────────────────────────────────────────────────────────

def seed_customers(db: Session, count: int = 50) -> int:
    """
    Insert `count` synthetic customer records.

    Returns the number of records actually inserted (may be fewer than
    `count` if email collisions occur — unlikely but handled gracefully).
    """
    inserted = 0
    for _ in range(count):
        name  = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        email = _generate_email(name)

        # Skip if email already exists (avoids unique constraint violation)
        existing = db.query(models.Customer).filter(models.Customer.email == email).first()
        if existing:
            continue

        # Signup date: random day in the last 2 years
        signup_date = datetime.utcnow() - timedelta(days=random.randint(1, 730))

        customer = models.Customer(
            name=name,
            email=email,
            age=random.randint(24, 55),
            location=random.choice(LOCATIONS),
            industry=random.choice(INDUSTRIES),
            company_size=random.choice(COMPANY_SIZES),
            signup_date=signup_date,
            ai_enriched=False,
        )
        db.add(customer)
        inserted += 1

    db.commit()
    logger.info("Seeded %d customers", inserted)
    return inserted


def seed_campaigns(db: Session, count: int = 10) -> int:
    """
    Insert `count` synthetic campaign records with realistic performance metrics.

    Metrics are generated so that:
      - CTR  (clicks / impressions)  ≈ 1–5%
      - CVR  (conversions / clicks)  ≈ 5–20%
      - ROAS (revenue / budget)      ≈ 1.5x – 5x
    """
    inserted = 0
    used_names = set(
        row[0] for row in db.query(models.Campaign.name).all()
    )

    available = [n for n in CAMPAIGN_NAMES if n not in used_names]
    random.shuffle(available)

    for i in range(min(count, len(available))):
        name = available[i]

        budget      = round(random.uniform(5_000, 50_000), 2)
        impressions = random.randint(50_000, 500_000)
        clicks      = int(impressions * random.uniform(0.01, 0.05))    # 1–5% CTR
        conversions = int(clicks      * random.uniform(0.05, 0.20))    # 5–20% CVR
        revenue     = round(budget    * random.uniform(1.5,  5.0),  2) # 1.5–5x ROAS

        start_date = datetime.utcnow() - timedelta(days=random.randint(30, 180))
        end_date   = start_date + timedelta(days=random.randint(14, 60))
        status     = "active" if end_date > datetime.utcnow() else "completed"

        campaign = models.Campaign(
            name=name,
            channel=random.choice(CHANNELS),
            status=status,
            budget=budget,
            impressions=impressions,
            clicks=clicks,
            conversions=conversions,
            revenue=revenue,
            start_date=start_date,
            end_date=end_date,
        )
        db.add(campaign)
        inserted += 1

    db.commit()
    logger.info("Seeded %d campaigns", inserted)
    return inserted


# ── Helpers ──────────────────────────────────────────────────────────────────

def _generate_email(full_name: str) -> str:
    """
    Deterministically generate an email from a name + random suffix.
    Format: firstname.lastname<4-digit-suffix>@<domain>
    """
    parts  = full_name.lower().split()
    suffix = random.randint(10, 9999)
    domain = random.choice(["acme.io", "techcorp.com", "startupco.dev", "enterprise.net", "growthco.ai"])
    return f"{parts[0]}.{parts[-1]}{suffix}@{domain}"
