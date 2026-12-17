"""Safe business metric calculations for Voice AI campaign operations."""


def safe_divide(numerator: float, denominator: float) -> float:
    """Safely divide two numbers, returning 0.0 when denominator is zero or falsy."""
    if not denominator or denominator <= 0:
        return 0.0
    return float(numerator) / float(denominator)


def calculate_percentage(part: float, total: float, decimals: int = 2) -> float:
    """Return (part / total) * 100 rounded cleanly, handling zero denominators."""
    return round(safe_divide(part, total) * 100.0, decimals)


def calculate_connectivity_rate(connected_calls: int, total_calls: int) -> float:
    """Connectivity Rate = (Connected Calls / Total Calls) * 100."""
    return calculate_percentage(connected_calls, total_calls)


def calculate_conversion_rate(successful_conversions: int, connected_calls: int) -> float:
    """Conversion Rate = (Successful Conversions / Connected Calls) * 100."""
    return calculate_percentage(successful_conversions, connected_calls)


def calculate_failed_call_rate(failed_calls: int, total_calls: int) -> float:
    """Failed Call Rate = (Failed Calls / Total Calls) * 100."""
    return calculate_percentage(failed_calls, total_calls)


def calculate_qa_pass_rate(passed_tests: int, total_tests: int) -> float:
    """QA Pass Rate = (Passed Tests / Total Tests) * 100."""
    return calculate_percentage(passed_tests, total_tests)


def format_duration(seconds: float) -> str:
    """Format seconds into human-readable 'Xm Ys' string."""
    if not seconds or seconds <= 0:
        return "0m 0s"
    total_sec = int(round(seconds))
    mins, secs = divmod(total_sec, 60)
    return f"{mins}m {secs}s"


def classify_campaign_health(
    connectivity_rate: float,
    failed_rate: float,
    min_connectivity: float = 60.0,
    max_failed_rate: float = 20.0,
) -> str:
    """Classify campaign health based on connectivity and failure rate thresholds."""
    if failed_rate > max_failed_rate or connectivity_rate < (min_connectivity - 10.0):
        return "Critical"
    if connectivity_rate < min_connectivity or failed_rate > (max_failed_rate * 0.75):
        return "Warning"
    return "Healthy"
