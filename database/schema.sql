-- Voice AI Campaign Monitoring, Quality Assurance & Operations Management System
-- PostgreSQL Database Schema

CREATE SEQUENCE IF NOT EXISTS seq_ticket_id START 1;
CREATE SEQUENCE IF NOT EXISTS seq_qa_test_id START 1;
CREATE SEQUENCE IF NOT EXISTS seq_alert_id START 1;
CREATE SEQUENCE IF NOT EXISTS seq_import_id START 1;

-- 1. Clients Table
CREATE TABLE IF NOT EXISTS clients (
    client_id       VARCHAR(20) PRIMARY KEY,
    client_name     VARCHAR(150) NOT NULL UNIQUE,
    industry        VARCHAR(80) NOT NULL,
    account_manager VARCHAR(100) NOT NULL,
    contact_email   VARCHAR(150) NOT NULL,
    tier            VARCHAR(30) NOT NULL DEFAULT 'Enterprise'
                    CHECK (tier IN ('Enterprise', 'Mid-Market', 'Growth')),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Campaigns Table
CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id      VARCHAR(20) PRIMARY KEY,
    client_id        VARCHAR(20) NOT NULL REFERENCES clients(client_id) ON DELETE RESTRICT,
    campaign_name    VARCHAR(180) NOT NULL,
    campaign_type    VARCHAR(60) NOT NULL DEFAULT 'Outbound Sales',
    start_date       DATE NOT NULL,
    end_date         DATE NOT NULL,
    target_calls     INTEGER NOT NULL DEFAULT 500 CHECK (target_calls > 0),
    campaign_status  VARCHAR(20) NOT NULL
                     CHECK (campaign_status IN ('Active', 'Paused', 'Completed', 'Scheduled')),
    ai_agent_version VARCHAR(30) NOT NULL DEFAULT 'v2.4-Sales',
    created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_campaign_dates CHECK (end_date >= start_date)
);

-- 3. Call Records Table
CREATE TABLE IF NOT EXISTS call_records (
    call_id             VARCHAR(30) PRIMARY KEY,
    campaign_id         VARCHAR(20) NOT NULL REFERENCES campaigns(campaign_id) ON DELETE CASCADE,
    customer_name       VARCHAR(120) NOT NULL,
    customer_phone      VARCHAR(20) NOT NULL,
    call_timestamp      TIMESTAMP NOT NULL,
    call_duration_sec   INTEGER NOT NULL DEFAULT 0 CHECK (call_duration_sec >= 0),
    call_status         VARCHAR(20) NOT NULL CHECK (call_status IN ('Connected', 'Failed')),
    failure_reason      VARCHAR(60) NULL CHECK (
                            failure_reason IS NULL OR failure_reason IN (
                                'Network Failure',
                                'Customer Not Reachable',
                                'Invalid Phone Number',
                                'Call Disconnected',
                                'AI Agent Error',
                                'No Response',
                                'Other'
                            )
                        ),
    conversion_status   BOOLEAN NOT NULL DEFAULT FALSE,
    ai_confidence_score NUMERIC(5, 2) NOT NULL DEFAULT 0.00
                        CHECK (ai_confidence_score >= 0 AND ai_confidence_score <= 100),
    recording_url       TEXT NULL,
    transcript          JSONB NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_failure_logic CHECK (
        (call_status = 'Connected' AND failure_reason IS NULL)
        OR (call_status = 'Failed' AND failure_reason IS NOT NULL AND conversion_status = FALSE)
    )
);

-- 4. Operational Tickets Table
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id        VARCHAR(20) PRIMARY KEY DEFAULT ('TKT-' || LPAD(nextval('seq_ticket_id')::TEXT, 4, '0')),
    ticket_title     VARCHAR(200) NOT NULL,
    description      TEXT NOT NULL,
    ticket_category  VARCHAR(40) NOT NULL CHECK (
                         ticket_category IN (
                             'Campaign Setup',
                             'Campaign Changes',
                             'Data Import',
                             'Report Field Update',
                             'Connectivity Issue',
                             'AI Agent Issue',
                             'Product Bug',
                             'Other'
                         )
                     ),
    campaign_id      VARCHAR(20) NOT NULL REFERENCES campaigns(campaign_id) ON DELETE CASCADE,
    priority         VARCHAR(20) NOT NULL CHECK (priority IN ('Low', 'Medium', 'High', 'Critical')),
    assigned_team    VARCHAR(60) NOT NULL,
    created_date     DATE NOT NULL DEFAULT CURRENT_DATE,
    due_date         DATE NOT NULL,
    ticket_status    VARCHAR(20) NOT NULL DEFAULT 'Open'
                     CHECK (ticket_status IN ('Open', 'In Progress', 'Testing', 'Completed', 'Blocked')),
    resolution_notes TEXT NOT NULL DEFAULT '',
    updated_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_ticket_dates CHECK (due_date >= created_date)
);

-- 5. QA Tests Table
CREATE TABLE IF NOT EXISTS qa_tests (
    test_id                  VARCHAR(20) PRIMARY KEY DEFAULT ('QA-' || LPAD(nextval('seq_qa_test_id')::TEXT, 4, '0')),
    ticket_id                VARCHAR(20) NOT NULL REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    campaign_id              VARCHAR(20) NOT NULL REFERENCES campaigns(campaign_id) ON DELETE CASCADE,
    test_date                TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    call_connection_status   BOOLEAN NOT NULL,
    ai_agent_response_status BOOLEAN NOT NULL,
    correct_campaign_used    BOOLEAN NOT NULL DEFAULT TRUE,
    data_accuracy_status     BOOLEAN NOT NULL,
    results_stored_correctly BOOLEAN NOT NULL DEFAULT TRUE,
    call_flow_status         BOOLEAN NOT NULL,
    test_result              VARCHAR(15) NOT NULL CHECK (test_result IN ('Passed', 'Failed')),
    tester_name              VARCHAR(80) NOT NULL DEFAULT 'Ops QA Lead',
    tester_comments          TEXT NOT NULL DEFAULT ''
);

-- 6. Campaign Alerts Table
CREATE TABLE IF NOT EXISTS campaign_alerts (
    alert_id     VARCHAR(20) PRIMARY KEY DEFAULT ('ALT-' || LPAD(nextval('seq_alert_id')::TEXT, 4, '0')),
    campaign_id  VARCHAR(20) NOT NULL REFERENCES campaigns(campaign_id) ON DELETE CASCADE,
    alert_rule   VARCHAR(80) NOT NULL,
    severity     VARCHAR(20) NOT NULL CHECK (severity IN ('Warning', 'Critical')),
    alert_reason TEXT NOT NULL,
    detected_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    alert_status VARCHAR(20) NOT NULL DEFAULT 'Open'
                 CHECK (alert_status IN ('Open', 'Investigating', 'Resolved')),
    resolved_at  TIMESTAMP NULL
);

-- 7. Data Import Logs Table
CREATE TABLE IF NOT EXISTS data_import_logs (
    import_id         VARCHAR(20) PRIMARY KEY DEFAULT ('IMP-' || LPAD(nextval('seq_import_id')::TEXT, 4, '0')),
    file_name         VARCHAR(200) NOT NULL,
    uploaded_by       VARCHAR(80) NOT NULL DEFAULT 'Ops Engineer',
    uploaded_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_records     INTEGER NOT NULL CHECK (total_records >= 0),
    valid_records     INTEGER NOT NULL CHECK (valid_records >= 0),
    invalid_records   INTEGER NOT NULL CHECK (invalid_records >= 0),
    duplicate_records INTEGER NOT NULL CHECK (duplicate_records >= 0),
    error_summary     TEXT NOT NULL DEFAULT '',
    import_status     VARCHAR(30) NOT NULL
                      CHECK (import_status IN ('Completed', 'Partial Success', 'Rejected'))
);

-- Performance Indexes on Frequently Filtered Columns
CREATE INDEX IF NOT EXISTS idx_campaigns_client_status ON campaigns(client_id, campaign_status);
CREATE INDEX IF NOT EXISTS idx_campaigns_dates ON campaigns(start_date, end_date);

CREATE INDEX IF NOT EXISTS idx_calls_campaign_ts ON call_records(campaign_id, call_timestamp);
CREATE INDEX IF NOT EXISTS idx_calls_status ON call_records(call_status);
CREATE INDEX IF NOT EXISTS idx_calls_failure_reason ON call_records(failure_reason) WHERE failure_reason IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_calls_timestamp_date ON call_records((call_timestamp::DATE));

CREATE INDEX IF NOT EXISTS idx_tickets_campaign_status ON tickets(campaign_id, ticket_status);
CREATE INDEX IF NOT EXISTS idx_tickets_due_date ON tickets(due_date);
CREATE INDEX IF NOT EXISTS idx_tickets_category ON tickets(ticket_category);

CREATE INDEX IF NOT EXISTS idx_qa_ticket ON qa_tests(ticket_id, test_date DESC);
CREATE INDEX IF NOT EXISTS idx_qa_campaign ON qa_tests(campaign_id, test_result);

CREATE INDEX IF NOT EXISTS idx_alerts_campaign_status ON campaign_alerts(campaign_id, alert_status);
CREATE INDEX IF NOT EXISTS idx_alerts_severity ON campaign_alerts(severity, detected_at DESC);
