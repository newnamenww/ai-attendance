"""
Maintains a per-person activity timeline across all cameras.
Consumed by the Event Manager and useful for audit/debugging.
"""

import time
from datetime import datetime
from threading import Lock
from utils.logger import log_event, log_error, log_debug


class TimelineEngine:

    def __init__(self):
        # person_id → list of timeline entries
        self._timelines: dict[str, list[dict]] = {}
        self._lock = Lock()
        log_event("TIMELINE_ENGINE_INIT")

    def record_attendance(self, record: dict) -> None:
        """Called by EventManager when a paired attendance record is created."""
        person_id = record.get("person_id", "UNKNOWN")
        try:
            with self._lock:
                self._timelines.setdefault(person_id, []).append({
                    "type":           "ATTENDANCE",
                    "record":         record,
                    "logged_at":      time.time(),
                    "logged_readable": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
            log_debug("TIMELINE_ATTENDANCE_ADDED", {"person_id": person_id})
        except Exception as e:
            log_error("TIMELINE_RECORD_ERROR", e, {"person_id": person_id})

    def record_raw_event(self, event: dict) -> None:
        """Record a raw ENTRY/EXIT event for detailed audit trail."""
        person_id = event.get("person_id", "UNKNOWN")
        try:
            with self._lock:
                self._timelines.setdefault(person_id, []).append({
                    "type":           "RAW_EVENT",
                    "event":          event,
                    "logged_at":      time.time(),
                    "logged_readable": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
        except Exception as e:
            log_error("TIMELINE_RAW_EVENT_ERROR", e)

    def get_timeline(self, person_id: str) -> list[dict]:
        with self._lock:
            return list(self._timelines.get(person_id, []))

    def get_all(self) -> dict:
        with self._lock:
            return {k: list(v) for k, v in self._timelines.items()}