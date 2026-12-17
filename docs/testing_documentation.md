# Testing Documentation

## Automated Test Suite (`tests/test_core.py`)
Run inside the project or container with:
```bash
pytest -v
```

### Covered Scenarios
1. **Safe Rate Calculations:** Connectivity, Conversion, Failed Call Rate, QA Pass Rate, and division-by-zero safety (`0` denominator returns `0.0`).
2. **Health Classification & Formatting:** Healthy/Warning/Critical thresholds and human-readable duration formatting.
3. **QA Checklist Logic:** Enforces all 6 boolean checks must pass for `Passed`; any single failure produces `Failed`.
4. **CSV Validation Engine:** Verifies detection of duplicate `call_id` (both within CSV and against PostgreSQL), missing `campaign_id`, invalid timestamps, negative durations, invalid AI confidence scores, and unknown failure categories while preserving valid rows.

## Manual End-to-End Verification Checklist
- [x] PostgreSQL container starts healthy and initializes 7 tables from `schema.sql`.
- [x] `seed_data.py` seeds 10 clients, 20 campaigns, 5,000 calls, 100 tickets, 150 QA tests, 50 alerts.
- [x] Streamlit dashboard renders on `http://localhost:8501` with live DB filters.
- [x] Uploading `data/sample_calls.csv` catches all 9 intentional bad/duplicate rows and allows committing the 105 valid rows.
- [x] Attempting to close a `Campaign Setup` ticket without Passed QA is blocked by the QA Gate.
- [x] All 15 queries in SQL Analytics execute against PostgreSQL without errors.
