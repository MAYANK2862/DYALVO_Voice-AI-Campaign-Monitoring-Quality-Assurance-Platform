# Operational Workflow & System Flow

## How the System Works Step-by-Step

1. **Data Starts in PostgreSQL:**
   When the app starts, `database/schema.sql` sets up 7 linked tables and `database/seed_data.py` loads realistic synthetic Voice AI calling data (10 clients, 20 campaigns, 5,000 call logs, 100 tickets, 150 QA tests, 50 alerts).

2. **Monitoring & Failure Investigation:**
   - **Overview Dashboard** queries PostgreSQL dynamically to compute all 8 KPI cards and 6 interactive charts.
   - **Campaign Monitoring** computes safe Connectivity, Conversion, and Failure rates per campaign and highlights underperforming campaigns.
   - **Failed Call Analysis** groups unsuccessful calls by the 7 standard failure categories so Ops knows whether a problem is Carrier/Network, Bad Phone Data, or an AI Agent bug.

3. **Proactive Alerts -> Tickets -> QA Gate:**
   - **Automated Alerts Center** scans campaign metrics against thresholds (e.g., `< 60%` connectivity, `> 20%` failure rate, sudden volume drop, AI error spike) and logs `Open` alerts.
   - **Ticket Management** tracks action items (`Open -> In Progress -> Testing -> Completed` or `Blocked`) and flags overdue tickets.
   - **QA & Testing Gate:** Before any `Campaign Setup` or `Campaign Changes` ticket can be marked `Completed`, an Ops/QA engineer must log a passing 6-point test call. If any check fails, the ticket automatically returns to `In Progress` or `Testing`.

4. **Safe CSV Ingestion & Continuous Improvement:**
   - **Data Import & Validation** screens uploaded CSV files row-by-row, separates valid rows from duplicates/errors, blocks bad rows from entering PostgreSQL, and exports an error report CSV.
   - **SQL Analytics, Reports & Process Improvements** provide 15 ready business queries, downloadable CSV/Google Sheets exports, and data-backed recommendations based on recurring operational bottlenecks.
