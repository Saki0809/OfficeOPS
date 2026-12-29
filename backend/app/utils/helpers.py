from datetime import datetime, timezone
import re
import uuid


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        cleaned = ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def new_uuid() -> str:
    return str(uuid.uuid4())


def detect_language_hint(text: str, preferred: str = "auto") -> str:
    """Detect whether input is Telugu script, Tenglish (romanized Telugu), or English."""
    if preferred in ("en-IN", "te-IN", "tenglish"):
        return preferred
    if not text:
        return "en-IN"
    # Telugu Unicode block U+0C00–U+0C7F
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te-IN"
    lower = text.lower()
    tenglish_markers = [
        "naaku", "naku", "kavali", "kavala", "undha", "unda", "unnaya", "unnayi",
        "cheyyi", "cheyyala", "cheyandi", "pani", "cheskovali", "kosam", "ante",
        "naa", "maa", "em", "enti", "ela", "eppudu", "ticket raise", "avthundhi",
        "ledhu", "ledu", "avunu", "sare", "cheppandi", "chudu", "chudandi", "kotha",
        "slow ga", "work avvatledu", "problem undi", "kudaradam", "onboard chey",
    ]
    if any(marker in lower for marker in tenglish_markers):
        return "tenglish"
    return "en-IN"


def language_to_bcp47(lang: str) -> str:
    if lang == "te-IN":
        return "te-IN"
    if lang == "tenglish":
        return "te-IN"
    return "en-IN"


def evaluate_device_health(
    cpu_percent: float,
    ram_percent: float,
    disk_percent: float,
    network_connected: bool,
    cpu_warn: float = 75.0,
    cpu_crit: float = 90.0,
    ram_warn: float = 80.0,
    ram_crit: float = 90.0,
    disk_warn: float = 85.0,
    disk_crit: float = 95.0,
) -> str:
    if not network_connected:
        return "warning"
    if cpu_percent >= cpu_crit or ram_percent >= ram_crit or disk_percent >= disk_crit:
        return "critical"
    if cpu_percent >= cpu_warn or ram_percent >= ram_warn or disk_percent >= disk_warn:
        return "warning"
    return "healthy"
