# Synthetic Analytics Dashboard

An AI-powered customer analytics platform that generates synthetic B2B customer data and enriches it with LLM-generated insights — segments, churn risk, predicted lifetime value, and recommended actions.

Built with **FastAPI**, **SQLite**, **React**, and **Ollama** (local LLM, no API costs).

---

## What it does

1. **Seed Data** — Generates fake B2B customers (name, company, industry, location) and marketing campaigns with random performance metrics.

2. **AI Enrichment** — Sends each customer profile to a local LLM (via Ollama) which returns:
   - **Segment** — High Value / Growth Potential / At Risk / Dormant / New Lead
   - **Predicted LTV** — estimated annual revenue in USD
   - **Churn Risk** — 0.0 (safe) to 1.0 (leaving)
   - **Persona** — short archetype label (e.g. "Cost-Conscious Startup")
   - **Recommended Action** — one sentence for the sales/CS team
   - **Top Interests** — 3 relevant topics

3. **Dashboard** — Visualizes everything: KPI cards, campaign revenue bar chart, segment breakdown, full customer table, and structured data quality logs.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python) |
| Database | SQLite (dev) / PostgreSQL (prod) via SQLAlchemy ORM |
| AI | Ollama — runs locally, no API key needed |
| Frontend | React (via CDN, no build step) |

---

## Getting Started

### 1. Install dependencies

```bash
uv venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

### 2. Set up Ollama

Install Ollama from [ollama.com](https://ollama.com) and pull a model:

```bash
ollama pull llama3
ollama serve
```

### 3. Configure environment

```bash
cp .env.example .env
```

If you want to use OpenAI instead of Ollama, add your key to `.env` and update `services/ai_enrichment.py` with the OpenAI base URL and model.

### 4. Run the server

```bash
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser.

---

## Usage

1. Click **Seed Data** to populate the database with synthetic customers and campaigns
2. Click **Enrich All** to run AI analysis on all customers (or click **Enrich** per row)
3. Watch the segments and KPIs populate as enrichment completes

---

## Project Structure

```
├── main.py                  # FastAPI app entry point
├── models.py                # SQLAlchemy ORM models (Customer, Campaign, DataLog)
├── schemas.py               # Pydantic request/response schemas
├── database.py              # DB engine and session setup
├── routers/
│   ├── customers.py         # Customer CRUD + enrichment endpoints
│   ├── campaigns.py         # Campaign endpoints
│   └── analytics.py        # Summary, segments, trends, logs endpoints
├── services/
│   ├── ai_enrichment.py     # LLM enrichment logic (Ollama / OpenAI)
│   └── seed.py              # Synthetic data generator
└── static/
    └── index.html           # React frontend (single file, CDN)
```

---

## API Docs

FastAPI auto-generates interactive docs at **http://localhost:8000/docs**
