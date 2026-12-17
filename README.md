# DYALVO – Voice AI Campaign Monitoring & Quality Assurance Platform
*Turning Conversations Into Intelligence.*

An industry-oriented internal operations platform inspired by outcome-driven Voice AI calling operations (such as SquadStack.ai). Built using **Python, PostgreSQL, SQL, Streamlit, Pandas, and Plotly** with 100% synthetic enterprise & call data.

> **Disclaimer:** This is an independently developed demonstration project using completely synthetic data. It does not access or represent any real company's internal systems or customer phone records.

---

## 1. Business Problem
Voice AI calling teams manage dozens of concurrent outbound campaigns across enterprise clients. Operations and Technical Operations teams face daily bottlenecks:
- Tracking real-time call connectivity, conversion rates, and failure root causes across campaigns.
- Detecting carrier/network drops, invalid lead numbers, or AI agent errors before SLAs are breached.
- Preventing premature closure of campaign configuration tickets without pre-release test-call QA verification.
- Validating client-supplied lead CSVs so malformed rows and duplicate call IDs do not corrupt reporting databases.
- Generating daily/weekly client reports and spotting repetitive manual work to automate.

---

## 2. Core Features (10 Operational Modules)
1. **Overview Dashboard** — 8 dynamic PostgreSQL KPIs + 6 interactive Plotly visualizations with date, campaign, and status filters.
2. **Campaign Monitoring** — Search, filter, health classification (`Healthy`, `Warning`, `Critical`), underperformer alerts, campaign inspector, and CSV export.
3. **Failed Call Analysis** — Breakdown across 7 failure categories (`Network Failure`, `Customer Not Reachable`, `Invalid Phone Number`, `Call Disconnected`, `AI Agent Error`, `No Response`, `Other`), daily failure trends, and individual record inspection.
4. **Automated Alerts Center** — Configurable rule engine (`Connectivity < 60%`, `Failed Rate > 20%`, `Sudden Volume Drop`, `AI Error Spike`) with `Open -> Investigating -> Resolved` workflow.
5. **Ticket Management** — Full CRUD for operational tickets across 8 categories, team assignment, overdue SLA tracking, resolution notes, and **QA closure gate**.
6. **QA & Testing** — Simulated 6-point pre-closure test-call checklist. Tickets in `Campaign Setup` or `Campaign Changes` cannot be marked `Completed` unless QA passes.
7. **Data Import & Validation** — CSV upload validator blocking missing/unknown campaign IDs, duplicate call IDs, bad timestamps, negative durations, and unknown failure reasons, with downloadable error CSV reports and audit logging.
8. **SQL Analytics** — 15 practical PostgreSQL queries (CTEs, joins, `FILTER`, `LAG()` window functions) executable live in the browser.
9. **Operational Reports** — Daily, Weekly, Failure, Ticket, QA, and Client-wise reports downloadable as CSV or Google Sheets-ready TSV.
10. **Process Improvements** — Dynamically surfaces repetitive bottlenecks strictly from observed database records.

---

## 3. Technology Stack
- **Backend & Processing:** Python 3.12, Pandas, SQLAlchemy, `psycopg2`
- **Database:** PostgreSQL 15+
- **Frontend & Visualizations:** Streamlit, Plotly
- **Reporting:** CSV / TSV (Google Sheets compatible) & `gspread` ready
- **Containerization & Testing:** Docker, Docker Compose, Pytest

---

## 4. System Architecture & Folder Structure
```text
voice_ai_operations/
├── app.py                     # Main Streamlit application & sidebar router
├── config.py                  # DB config, thresholds, domain constants
├── requirements.txt           # Python dependencies
├── Dockerfile                 # App container definition
├── docker-compose.yml         # PostgreSQL + Streamlit stack
├── database/
│   ├── schema.sql             # 7-table PostgreSQL schema + indexes
│   ├── db_connection.py       # Connection pool & query helpers
│   └── seed_data.py           # Synthetic generator (5,000+ records)
├── modules/                   # 10 functional Streamlit pages
├── utils/                     # Safe rate formulas, CSV validator, UI helpers
├── sql/analytics_queries.sql  # 15 PostgreSQL business analysis queries
├── data/sample_calls.csv      # Sample CSV with clean & error test rows
├── tests/test_core.py         # Pytest unit & validation tests
└── docs/                      # Schema, workflow & test documentation
```

---

## 5. Quick Start (Docker — Recommended)
```bash
cd voice_ai_operations
docker compose up -d --build
```
- The Streamlit app opens at **`http://localhost:8501`**
- The FastAPI Post-Call Webhook API & Swagger Docs open at **`http://localhost:8001/docs`** (`POST /api/webhooks/call-completed`, `POST /api/webhooks/simulate-calls`)
- PostgreSQL runs on **`localhost:5432`** (`DB: voice_ai_ops`, `User: ops_admin`)
- On first load, `app.py` automatically creates tables (if missing) and seeds **10 clients, 20 campaigns, 5,000 call records, 100 tickets, 150 QA tests, and 50 alerts**.

### Running Locally Without Docker
1. Create a PostgreSQL database `voice_ai_ops` and run `database/schema.sql`.
2. Install dependencies: `pip install -r requirements.txt`.
3. Seed sample data: `python -m database.seed_data`.
4. Launch dashboard: `streamlit run app.py`.

---

## 6. Running Automated Tests
```bash
pytest -v
```

---

## 7. Future Improvements
- Real-time webhook ingestion via FastAPI + message queue (Redis/Kafka).
- Scheduled Google Sheets sync via `gspread` service account cron job.
- Role-based access control (Ops Engineer, QA Lead, Client Success).
- Automated Slack/Email alert dispatch when Critical alerts remain Open > 2 hours.
