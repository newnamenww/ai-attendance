import json
import os
import time
from datetime import datetime
from threading import Lock
 
LOG_DIR = "logs"
LOG_FILE = os.path.join(LOG_DIR, "system.log")
 
_lock = Lock()
 
 
# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
 
def _ensure_log_dir() -> None:
    """Create log directory if it does not exist."""
    os.makedirs(LOG_DIR, exist_ok=True)
 
 
def _readable_ts() -> str:
    """Return a human-readable timestamp string."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]   # ms precision
 
 
def _build_entry(event: str, data: dict | None, level: str) -> dict:
    return {
        "level":    level,
        "event":    event,
        "ts":       time.time(),
        "time":     _readable_ts(),          # <-- human-readable, always present
        "data":     data or {}
    }
 
 
def _write(entry: dict) -> None:
    """Write entry to console and log file under a lock."""
    line = json.dumps(entry)
    try:
        _ensure_log_dir()
        with _lock:
            print(line)
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        # Logging must never crash the main process
        pass
 
 
# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
 
def log_info(event: str, data: dict | None = None) -> None:
    """General informational log."""
    _write(_build_entry(event, data, "INFO"))
 
 
def log_event(event: str, data: dict | None = None) -> None:
    """Alias for log_info — keeps backward compatibility."""
    _write(_build_entry(event, data, "INFO"))
 
 
def log_warn(event: str, data: dict | None = None) -> None:
    """Warning — something unexpected but non-fatal."""
    _write(_build_entry(event, data, "WARN"))
 
 
def log_error(event: str, error: Exception | str, data: dict | None = None) -> None:
    """
    Structured error log.
    Accepts an Exception object or a plain string.
    """
    payload = dict(data) if data else {}
    payload["error"] = str(error)
    _write(_build_entry(event, payload, "ERROR"))
 
 
def log_debug(event: str, data: dict | None = None) -> None:
    """
    Debug-level log.
    Set DEBUG_LOGGING=1 env var to enable; silent otherwise.
    """
    if os.environ.get("DEBUG_LOGGING") == "1":
        _write(_build_entry(event, data, "DEBUG"))
 
 
def log_resource_alert(cpu: float, memory: float,
                       status: str, recommendation: str) -> None:
    """Specialised resource-usage alert."""
    log_warn("RESOURCE_ALERT", {
        "cpu_pct":        cpu,
        "memory_pct":     memory,
        "status":         status,
        "recommendation": recommendation
    })
 
 
# ---------------------------------------------------------------------------
# Log reader (used by MissingEngine)
# ---------------------------------------------------------------------------
 
def read_log_entries(event_filter: list[str] | None = None) -> list[dict]:
    """
    Read all log entries from the log file.
    Optionally filter by a list of event name strings.
    Returns a list of entry dicts sorted by timestamp ascending.
    """
    entries = []
    if not os.path.exists(LOG_FILE):
        return entries
 
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if event_filter is None or entry.get("event") in event_filter:
                        entries.append(entry)
                except json.JSONDecodeError:
                    continue   # skip malformed lines silently
    except Exception as e:
        log_error("LOG_READ_ERROR", e)
 
    entries.sort(key=lambda e: e.get("ts", 0))
    return entries