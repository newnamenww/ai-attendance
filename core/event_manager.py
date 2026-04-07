"""
Receives raw ENTRY/EXIT events from all pipeline streams and produces
clean, paired attendance records.

Pairing logic:
  - Group events by person_id
  - Sort by wall_clock_time
  - Match first ENTRY → first subsequent EXIT
  - Unpaired ENTRY → flag EXIT_NOT_RECORDED
  - Unpaired EXIT  → flag ENTRY_NOT_RECORDED
  - Multiple ENTRYs before EXIT → keep earliest, flag MULTIPLE_ENTRIES
  - Multiple EXITs after ENTRY → keep latest, flag MULTIPLE_EXITS

Final record pushed to HRMS client and Timeline Engine.
Thread-safe.
"""

import time
from datetime import datetime
from threading import Lock
from collections import defaultdict

from utils.logger import log_event, log_error, log_warn, log_debug
from config.cooldown_config import (
    LOW_CONFIDENCE_THRESHOLD,
    HOVER_MINIMUM_DWELL_SECONDS,
    MIDNIGHT_FLAG_HOUR,
    MIDNIGHT_CLEAR_HOUR,
)


class EventManager:

    def __init__(self, hrms_client=None, timeline_engine=None):
        """
        hrms_client    : HRMSClient instance (optional, stub if None)
        timeline_engine: TimelineEngine instance (optional)
        """
        self.hrms      = hrms_client
        self.timeline  = timeline_engine

        # Raw event buffer: person_id → list of events (sorted by time)
        self._raw_events: dict[str, list[dict]] = defaultdict(list)

        # Finalized attendance records for the day
        self._attendance_records: list[dict] = []

        # Tracks which (person_id, date) combos have been paired today
        self._paired_keys: set[str] = set()

        self._lock = Lock()
        log_event("EVENT_MANAGER_INIT")

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------

    def record(self, event: dict) -> None:
        """
        Called by AttendanceService when a crossing is confirmed.
        event must contain at minimum:
          event_type, person_id, wall_clock_time, gateway_id, camera_id
        """
        try:
            person_id  = event.get("person_id", "UNKNOWN")
            event_type = event.get("event_type")

            with self._lock:
                self._raw_events[person_id].append(event)
                # Keep sorted by time
                self._raw_events[person_id].sort(
                    key=lambda e: e.get("wall_clock_time", 0)
                )

            log_debug("EVENT_RECORDED", {
                "person_id":  person_id,
                "event_type": event_type,
                "time":       event.get("wall_clock_readable")
            })

            # Attempt to pair immediately when an EXIT arrives
            if event_type == "EXIT":
                self._pair_events(person_id)

        except Exception as e:
            log_error("EVENT_RECORD_ERROR", e, {"event": event})

    # ------------------------------------------------------------------
    # Pairing logic
    # ------------------------------------------------------------------

    def _pair_events(self, person_id: str) -> None:
        """
        Attempt to pair ENTRY/EXIT events for a person.
        Called each time an EXIT arrives.
        """
        try:
            with self._lock:
                events = list(self._raw_events[person_id])

            entries = [e for e in events if e["event_type"] == "ENTRY"]
            exits   = [e for e in events if e["event_type"] == "EXIT"]

            if not entries or not exits:
                return

            # Take the earliest ENTRY and latest EXIT as the day's record
            entry = entries[0]
            exit_ = exits[-1]

            flags = []

            if len(entries) > 1:
                flags.append("MULTIPLE_ENTRIES")
                log_warn("MULTIPLE_ENTRIES_DETECTED", {
                    "person_id": person_id,
                    "count":     len(entries)
                })

            if len(exits) > 1:
                flags.append("MULTIPLE_EXITS")

            # Dwell time
            entry_ts = entry.get("wall_clock_time", 0)
            exit_ts  = exit_.get("wall_clock_time", 0)
            dwell    = exit_ts - entry_ts

            if dwell < HOVER_MINIMUM_DWELL_SECONDS:
                flags.append("HOVER")
                log_event("HOVER_DETECTED", {
                    "person_id":    person_id,
                    "dwell_seconds": round(dwell, 1)
                })

            # Cross-camera check
            if entry.get("camera_id") != exit_.get("camera_id"):
                flags.append("CROSS_CAMERA_ENTRY_EXIT")

            # Confidence check
            avg_score = (
                entry.get("score", 0.0) + exit_.get("score", 0.0)
            ) / 2.0

            if avg_score < LOW_CONFIDENCE_THRESHOLD:
                flags.append("LOW_CONFIDENCE")

            # Midnight flag
            exit_hour = datetime.fromtimestamp(exit_ts).hour
            if MIDNIGHT_FLAG_HOUR <= exit_hour or exit_hour < MIDNIGHT_CLEAR_HOUR:
                flags.append("MIDNIGHT_EXIT")
                flags.append("LOW_CONFIDENCE")

            record = self._build_record(person_id, entry, exit_, dwell,
                                        avg_score, flags)

            with self._lock:
                self._attendance_records.append(record)
                # Clear processed events
                self._raw_events[person_id] = []

            log_event("ATTENDANCE_RECORD_CREATED", {
                "person_id":     record["person_id"],
                "date":          record["date"],
                "entry_time":    record["entry_time"],
                "exit_time":     record["exit_time"],
                "duration_hours": record["duration_hours"],
                "flags":         flags
            })

            self._push_to_hrms(record)

            if self.timeline:
                try:
                    self.timeline.record_attendance(record)
                except Exception as e:
                    log_error("TIMELINE_RECORD_ERROR", e)

        except Exception as e:
            log_error("EVENT_PAIR_ERROR", e, {"person_id": person_id})

    @staticmethod
    def _build_record(person_id: str, entry: dict, exit_: dict,
                      dwell: float, score: float, flags: list) -> dict:
        entry_ts = entry.get("wall_clock_time", 0)
        exit_ts  = exit_.get("wall_clock_time", 0)

        return {
            "person_id":          person_id,
            "date":               datetime.fromtimestamp(entry_ts).strftime("%Y-%m-%d"),
            "entry_time":         datetime.fromtimestamp(entry_ts).strftime("%H:%M:%S"),
            "entry_time_ts":      entry_ts,
            "entry_camera":       entry.get("camera_id"),
            "entry_camera_label": entry.get("camera_label"),
            "entry_gateway":      entry.get("gateway_id"),
            "entry_footage":      entry.get("footage_name"),
            "entry_offset_s":     entry.get("footage_offset_seconds"),
            "exit_time":          datetime.fromtimestamp(exit_ts).strftime("%H:%M:%S"),
            "exit_time_ts":       exit_ts,
            "exit_camera":        exit_.get("camera_id"),
            "exit_camera_label":  exit_.get("camera_label"),
            "exit_gateway":       exit_.get("gateway_id"),
            "exit_footage":       exit_.get("footage_name"),
            "exit_offset_s":      exit_.get("footage_offset_seconds"),
            "duration_hours":     round(dwell / 3600.0, 4),
            "duration_readable":  _format_duration(dwell),
            "avg_confidence":     round(score, 4),
            "status":             "HOVER" if "HOVER" in flags else "PRESENT",
            "flags":              flags
        }

    # ------------------------------------------------------------------
    # End-of-day reconciliation
    # ------------------------------------------------------------------

    def reconcile_end_of_day(self) -> None:
        """
        Call once at end of business day.
        Any person with an ENTRY but no EXIT gets flagged EXIT_NOT_RECORDED.
        Any EXIT with no ENTRY gets flagged ENTRY_NOT_RECORDED.
        """
        try:
            with self._lock:
                snapshot = dict(self._raw_events)

            for person_id, events in snapshot.items():
                if not events:
                    continue

                entries = [e for e in events if e["event_type"] == "ENTRY"]
                exits   = [e for e in events if e["event_type"] == "EXIT"]

                if entries and not exits:
                    self._flag_unmatched(person_id, entries[0], "EXIT_NOT_RECORDED")
                elif exits and not entries:
                    self._flag_unmatched(person_id, exits[0], "ENTRY_NOT_RECORDED")

        except Exception as e:
            log_error("END_OF_DAY_RECONCILE_ERROR", e)

    def _flag_unmatched(self, person_id: str,
                        event: dict, flag: str) -> None:
        ts = event.get("wall_clock_time", time.time())
        record = {
            "person_id":    person_id,
            "date":         datetime.fromtimestamp(ts).strftime("%Y-%m-%d"),
            "entry_time":   datetime.fromtimestamp(ts).strftime("%H:%M:%S") if flag == "EXIT_NOT_RECORDED" else None,
            "exit_time":    datetime.fromtimestamp(ts).strftime("%H:%M:%S") if flag == "ENTRY_NOT_RECORDED" else None,
            "entry_camera": event.get("camera_id"),
            "exit_camera":  None,
            "duration_hours": None,
            "avg_confidence": event.get("score", 0.0),
            "status":       "INCOMPLETE",
            "flags":        [flag, "LOW_CONFIDENCE"]
        }
        with self._lock:
            self._attendance_records.append(record)

        log_warn("UNMATCHED_EVENT", {
            "person_id": person_id,
            "flag":      flag,
            "time":      event.get("wall_clock_readable")
        })
        self._push_to_hrms(record)

    # ------------------------------------------------------------------
    # HRMS push
    # ------------------------------------------------------------------

    def _push_to_hrms(self, record: dict) -> None:
        if self.hrms is None:
            return
        try:
            self.hrms.submit_attendance(record)
        except Exception as e:
            log_error("HRMS_PUSH_ERROR", e, {
                "person_id": record.get("person_id")
            })

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_records(self, date: str | None = None) -> list[dict]:
        """Return finalized attendance records, optionally filtered by date."""
        with self._lock:
            records = list(self._attendance_records)
        if date:
            records = [r for r in records if r.get("date") == date]
        return records

    def get_pending_events(self, person_id: str | None = None) -> list[dict]:
        """Return raw unpaired events (useful for Missing Engine)."""
        with self._lock:
            if person_id:
                return list(self._raw_events.get(person_id, []))
            return [e for evts in self._raw_events.values() for e in evts]

    def stats(self) -> dict:
        with self._lock:
            return {
                "total_records":        len(self._attendance_records),
                "persons_with_pending": len([
                    k for k, v in self._raw_events.items() if v
                ])
            }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _format_duration(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"