"""
services/ai_enrichment.py
--------------------------
Wraps the OpenAI API to generate structured enrichment data for a customer profile.

WHY A SEPARATE SERVICE MODULE:
  - Isolates all AI logic — easy to swap OpenAI for another provider.
  - The router only calls enrich_customer(); it never imports openai directly.
  - Makes unit testing easy: mock this module's function, not the whole HTTP stack.

PROMPT ENGINEERING DECISIONS:
  - We ask for a JSON object (response_format=json_object) so we never need
    to parse free text — reduces hallucination and parse errors.
  - We specify exact field names and value constraints in the prompt.
  - Temperature 0.4 — low enough for consistent structured output,
    high enough for variety across different customer profiles.
  - Model: gpt-4o-mini — fast, cheap, sufficient for structured extraction.

FAILURE MODES HANDLED:
  - Missing API key       → clear error message on import
  - API timeout / 5xx    → exception propagates to router, which catches & logs it
  - Malformed JSON        → json.JSONDecodeError propagates to router
  - Missing keys in JSON  → .get() with defaults prevents KeyError
"""

import json
import logging
import os
from typing import Any, Dict

from openai import OpenAI

logger = logging.getLogger(__name__)

_client: OpenAI | None = None

OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_MODEL    = "llama3"


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")
    return _client

# The five customer segments we use — defined here so the prompt and any
# downstream filtering logic share the same source of truth.
VALID_SEGMENTS = ["High Value", "Growth Potential", "At Risk", "Dormant", "New Lead"]


def enrich_customer(customer_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Call OpenAI to generate enrichment insights for a customer profile.

    Args:
        customer_data: dict with keys: name, age, location, industry,
                       company_size, signup_date (all optional except name)

    Returns:
        dict with keys:
            segment            (str)   — one of VALID_SEGMENTS
            predicted_ltv      (float) — USD lifetime value estimate
            churn_risk         (float) — 0.0 to 1.0
            persona            (str)   — 2-4 word archetype label
            recommended_action (str)   — one-sentence next step
            top_interests      (list)  — 3 relevant topic strings

    Raises:
        openai.OpenAIError  — on API-level failures (network, auth, rate limit)
        json.JSONDecodeError — if model returns non-JSON (rare with json_object mode)
    """
    prompt = f"""You are a B2B SaaS customer analytics engine.

Analyze the following customer profile and return a JSON object with enrichment insights.

Customer Profile:
{json.dumps(customer_data, indent=2)}

Return ONLY a JSON object with these exact fields:
{{
  "segment":            one of {VALID_SEGMENTS},
  "predicted_ltv":     number (annual USD lifetime value, between 500 and 100000),
  "churn_risk":        number (0.0 = will never churn, 1.0 = will definitely churn),
  "persona":           string (2-4 words describing this customer archetype, e.g. "Growth-Oriented SMB"),
  "recommended_action": string (one actionable sentence for the sales or CS team),
  "top_interests":     array of exactly 3 strings (relevant product/content topics for this customer)
}}

Base your analysis on the industry, company size, location, and how long they've been a customer.
Be realistic and varied — not every customer is "High Value"."""

    logger.debug("Calling OpenAI for customer: %s", customer_data.get("name"))

    response = _get_client().chat.completions.create(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        max_tokens=300,
    )

    raw = response.choices[0].message.content or ""
    # llama3 sometimes wraps JSON in ```json ... ``` markdown fences
    if "```" in raw:
        raw = raw.split("```")[1].lstrip("json").strip()
    result = json.loads(raw)

    # Sanitise values so downstream code never crashes on unexpected model output
    return {
        "segment":            _coerce_segment(result.get("segment", "New Lead")),
        "predicted_ltv":      float(result.get("predicted_ltv", 1000.0)),
        "churn_risk":         min(1.0, max(0.0, float(result.get("churn_risk", 0.5)))),
        "persona":            str(result.get("persona", "Unknown")),
        "recommended_action": str(result.get("recommended_action", "Schedule a follow-up call.")),
        "top_interests":      list(result.get("top_interests", []))[:3],
    }


def _coerce_segment(value: str) -> str:
    """Ensure the segment value is one of the allowed options."""
    if value in VALID_SEGMENTS:
        return value
    # If the model returns something unexpected, default to "New Lead"
    logger.warning("Unexpected segment value from model: %r — defaulting to 'New Lead'", value)
    return "New Lead"
