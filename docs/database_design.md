# Database Design Documentation

## Overview
The PostgreSQL database (`voice_ai_ops`) enforces strict referential integrity using primary keys, foreign keys, `CHECK` constraints, PostgreSQL sequences (`TKT-XXXX`, `QA-XXXX`, `ALT-XXXX`, `IMP-XXXX`), and targeted B-tree/functional indexes.

## Tables
1. **`clients`** — Enterprise client accounts (`client_id` PK, `client_name` UNIQUE, `industry`, `account_manager`, `tier`).
2. **`campaigns`** — Outbound Voice AI campaigns (`campaign_id` PK, `client_id` FK -> `clients`, `start_date`, `end_date`, `target_calls`, `campaign_status`, `ai_agent_version`). Enforces `end_date >= start_date`.
3. **`call_records`** — Individual call attempts (`call_id` PK, `campaign_id` FK -> `campaigns`, `call_timestamp`, `call_duration_sec`, `call_status`, `failure_reason`, `conversion_status`, `ai_confidence_score`). Enforces status/failure consistency via `chk_failure_logic`.
4. **`tickets`** — Operational tickets (`ticket_id` PK, `ticket_category`, `campaign_id` FK -> `campaigns`, `priority`, `assigned_team`, `created_date`, `due_date`, `ticket_status`, `resolution_notes`). Enforces `due_date >= created_date`.
5. **`qa_tests`** — Simulated pre-closure test-call records (`test_id` PK, `ticket_id` FK -> `tickets`, `campaign_id` FK -> `campaigns`, 6 boolean checklist columns, `test_result`, `tester_comments`).
6. **`campaign_alerts`** — Rule-triggered operational alerts (`alert_id` PK, `campaign_id` FK -> `campaigns`, `alert_rule`, `severity`, `alert_reason`, `detected_at`, `alert_status`, `resolved_at`).
7. **`data_import_logs`** — Audit trail of CSV import batches (`import_id` PK, `file_name`, `total_records`, `valid_records`, `invalid_records`, `duplicate_records`, `error_summary`, `import_status`).

## Key Indexes
- `idx_calls_campaign_ts` on `call_records(campaign_id, call_timestamp)`
- `idx_calls_timestamp_date` on `call_records((call_timestamp::DATE))`
- `idx_calls_failure_reason` partial index on `failure_reason WHERE failure_reason IS NOT NULL`
- `idx_tickets_campaign_status`, `idx_tickets_due_date`
- `idx_qa_ticket`, `idx_alerts_campaign_status`
