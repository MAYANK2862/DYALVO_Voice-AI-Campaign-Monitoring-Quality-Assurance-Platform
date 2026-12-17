"""CSV call-record validation engine for the Data Import & Validation module."""

from dataclasses import dataclass
from typing import Iterable
import pandas as pd

from config import CALL_STATUSES, FAILURE_CATEGORIES


REQUIRED_COLUMNS = [
    "call_id",
    "campaign_id",
    "customer_name",
    "customer_phone",
    "call_timestamp",
    "call_duration_sec",
    "call_status",
    "failure_reason",
    "conversion_status",
    "ai_confidence_score",
]


@dataclass
class ValidationReport:
    """Structured result from validating an uploaded call records DataFrame."""

    total_records: int
    valid_df: pd.DataFrame
    errors_df: pd.DataFrame
    duplicate_count: int
    invalid_count: int
    missing_columns: list[str]


def _parse_bool(val: object) -> tuple[bool, bool]:
    """Parse boolean-like values safely. Returns (is_valid, parsed_bool)."""
    if pd.isna(val) or str(val).strip() == "":
        return True, False
    text = str(val).strip().lower()
    if text in ("true", "1", "yes", "y"):
        return True, True
    if text in ("false", "0", "no", "n"):
        return True, False
    return False, False


def validate_call_records_df(
    raw_df: pd.DataFrame,
    valid_campaign_ids: Iterable[str],
    existing_call_ids: Iterable[str],
) -> ValidationReport:
    """Validate uploaded call CSV rows without mutating the database.

    Detects missing campaign IDs, unknown campaign IDs, duplicate call IDs
    (both inside the CSV and against existing database records), invalid
    timestamps, missing/invalid call statuses, invalid durations, bad numeric
    confidence scores, and unknown failure categories.
    """
    df = raw_df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        err_df = pd.DataFrame(
            [{"row_number": 0, "call_id": "", "campaign_id": "", "error_type": "Schema Error", "error_detail": f"Missing required columns: {', '.join(missing_cols)}"}]
        )
        return ValidationReport(
            total_records=len(df),
            valid_df=pd.DataFrame(columns=REQUIRED_COLUMNS),
            errors_df=err_df,
            duplicate_count=0,
            invalid_count=len(df),
            missing_columns=missing_cols,
        )

    campaign_set = {str(c).strip() for c in valid_campaign_ids}
    existing_set = {str(c).strip() for c in existing_call_ids}
    seen_in_csv: set[str] = set()

    valid_rows: list[dict] = []
    error_rows: list[dict] = []
    duplicate_count = 0
    invalid_row_indices: set[int] = set()

    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # +2 accounts for 1-based index + header row
        call_id = "" if pd.isna(row["call_id"]) else str(row["call_id"]).strip()
        campaign_id = "" if pd.isna(row["campaign_id"]) else str(row["campaign_id"]).strip()
        customer_name = "" if pd.isna(row["customer_name"]) else str(row["customer_name"]).strip()
        customer_phone = "" if pd.isna(row["customer_phone"]) else str(row["customer_phone"]).strip()
        raw_ts = row["call_timestamp"]
        raw_dur = row["call_duration_sec"]
        call_status = "" if pd.isna(row["call_status"]) else str(row["call_status"]).strip()
        failure_reason = "" if pd.isna(row["failure_reason"]) else str(row["failure_reason"]).strip()
        raw_conv = row["conversion_status"]
        raw_conf = row["ai_confidence_score"]

        row_errors: list[tuple[str, str]] = []
        is_duplicate = False

        # 1. Call ID & Duplicate checks
        if not call_id:
            row_errors.append(("Missing Call ID", "call_id cannot be blank."))
        elif call_id in existing_set:
            is_duplicate = True
            row_errors.append(("Duplicate Call ID (DB)", f"call_id '{call_id}' already exists in database."))
        elif call_id in seen_in_csv:
            is_duplicate = True
            row_errors.append(("Duplicate Call ID (CSV)", f"call_id '{call_id}' appears multiple times in uploaded CSV."))
        else:
            seen_in_csv.add(call_id)

        # 2. Campaign ID check
        if not campaign_id:
            row_errors.append(("Missing Campaign ID", "campaign_id is required."))
        elif campaign_id not in campaign_set:
            row_errors.append(("Unknown Campaign ID", f"campaign_id '{campaign_id}' does not exist in campaigns table."))

        # 3. Customer fields
        if not customer_name:
            row_errors.append(("Missing Customer Name", "customer_name cannot be empty."))
        if not customer_phone:
            row_errors.append(("Missing Customer Phone", "customer_phone cannot be empty."))

        # 4. Timestamp check
        parsed_ts = pd.to_datetime(raw_ts, errors="coerce")
        if pd.isna(parsed_ts):
            row_errors.append(("Invalid Timestamp", f"call_timestamp '{raw_ts}' is not a valid date/time."))

        # 5. Duration numeric & non-negative integer check
        dur_num = pd.to_numeric(raw_dur, errors="coerce")
        if pd.isna(dur_num) or float(dur_num) < 0 or float(dur_num) != int(float(dur_num)):
            row_errors.append(("Invalid Call Duration", f"call_duration_sec '{raw_dur}' must be a non-negative integer."))
            dur_int = 0
        else:
            dur_int = int(float(dur_num))

        # 6. Call status check
        if not call_status:
            row_errors.append(("Missing Call Status", "call_status cannot be blank."))
        elif call_status not in CALL_STATUSES:
            row_errors.append(("Invalid Call Status", f"call_status '{call_status}' must be one of {CALL_STATUSES}."))

        # 7. Failure category & status consistency check
        if call_status == "Failed":
            if not failure_reason:
                row_errors.append(("Missing Failure Category", "Failed calls must specify a failure_reason."))
            elif failure_reason not in FAILURE_CATEGORIES:
                row_errors.append(("Unknown Failure Category", f"failure_reason '{failure_reason}' is not recognized."))
        elif call_status == "Connected" and failure_reason:
            row_errors.append(("Inconsistent Failure Reason", "Connected calls must have an empty failure_reason."))

        # 8. Conversion boolean & numeric confidence check
        conv_ok, conv_bool = _parse_bool(raw_conv)
        if not conv_ok:
            row_errors.append(("Invalid Conversion Flag", f"conversion_status '{raw_conv}' must be True/False."))
        elif call_status == "Failed" and conv_bool:
            row_errors.append(("Invalid Conversion Logic", "Failed calls cannot be marked as converted."))

        conf_num = pd.to_numeric(raw_conf, errors="coerce")
        if pd.isna(conf_num) or float(conf_num) < 0 or float(conf_num) > 100:
            row_errors.append(("Invalid AI Confidence Score", f"ai_confidence_score '{raw_conf}' must be a number between 0 and 100."))
            conf_val = 0.0
        else:
            conf_val = round(float(conf_num), 2)

        if row_errors:
            invalid_row_indices.add(row_num)
            if is_duplicate:
                duplicate_count += 1
            for err_type, err_detail in row_errors:
                error_rows.append(
                    {
                        "row_number": row_num,
                        "call_id": call_id,
                        "campaign_id": campaign_id,
                        "error_type": err_type,
                        "error_detail": err_detail,
                    }
                )
        else:
            valid_rows.append(
                {
                    "call_id": call_id,
                    "campaign_id": campaign_id,
                    "customer_name": customer_name,
                    "customer_phone": customer_phone,
                    "call_timestamp": parsed_ts.to_pydatetime(),
                    "call_duration_sec": dur_int,
                    "call_status": call_status,
                    "failure_reason": failure_reason if failure_reason else None,
                    "conversion_status": conv_bool,
                    "ai_confidence_score": conf_val,
                }
            )

    valid_df = pd.DataFrame(valid_rows, columns=REQUIRED_COLUMNS) if valid_rows else pd.DataFrame(columns=REQUIRED_COLUMNS)
    errors_df = pd.DataFrame(error_rows) if error_rows else pd.DataFrame(
        columns=["row_number", "call_id", "campaign_id", "error_type", "error_detail"]
    )
    non_dup_invalid = max(len(invalid_row_indices) - duplicate_count, 0)

    return ValidationReport(
        total_records=len(df),
        valid_df=valid_df,
        errors_df=errors_df,
        duplicate_count=duplicate_count,
        invalid_count=non_dup_invalid,
        missing_columns=[],
    )
