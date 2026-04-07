"""
Detects timeline gaps and classifies errors for admin review.

Responsibilities:
  1. Startup gap detection — reads log to find last shutdown time;
     flags a MISSING_WINDOW if the gap exceeds threshold.
  2. Runtime error classification — monitors for consecutive FRAME_FAIL
     or processing errors; packages them as REPROCESS_REQUESTs.
  3. Writes pending admin approvals to data/pending_approvals.json.
"""

import json
import os
import time
from datetime import datetime
from threading import Lock

from utils.logger import log_event, log_error, log_warn, read_log_entries
from config.cooldown_config import (
    MISSING_WINDOW_FLAG_SECONDS,
    INPUT_ERROR_CONSECUTIVE_THRESHOLD,
    PROCESSING_ERROR_CONSECUTIVE_THRESHOLD,
)

APPROVALS_FILE = "data/pending_approvals.json"

_INPUT_ERROR_EVENTS    = {"FRAME_FAIL", "INPUT_READ_ERROR", "CAMERA_ERROR"}
_PROCESSING_ERROR_EVENTS = {
    "FACE_EMBEDDING_ERROR", "DETECTION_ERROR",
    "TRACKING_ERROR", "EMBEDDING_PIPELINE_ERROR"
}


class MissingEngine:

    def __init__(self):
        self._lock = Lock()
        self._input_error_streak:      int = 0
        self._processing_error_streak: int = 0
        self._pending_approvals: list[dict] = self._load_approvals()
        log_event("MISSING_ENGINE_INIT")

    # ------------------------------------------------------------------
    # Startup gap detection
    # ------------------------------------------------------------------

    def check_startup_gap(self) -> None:
        """
        Call once at system boot.
        Reads the log to find the last SYSTEM_SHUTDOWN timestamp.
        If the gap to now exceeds MISSING_WINDOW_FLAG_SECONDS, raises a
        MISSING_WINDOW approval request.
        """
        try:
            entries = read_log_entries(
                event_filter=["SYSTEM_SHUTDOWN", "SYSTEM_BOOT"]
            )

            shutdowns = [e for e in entries if e["event"] == "SYSTEM_SHUTDOWN"]

            if not shutdowns:
                log_event("MISSING_ENGINE_NO_PRIOR_SHUTDOWN")
                return

            last_shutdown = shutdowns[-1]
            last_ts = last_shutdown.get("ts", 0)
            gap = time.time() - last_ts

            log_event("MISSING_ENGINE_GAP_CHECK", {
                "last_shutdown":      last_shutdown.get("time"),
                "gap_seconds":        round(gap, 1),
                "threshold_seconds":  MISSING_WINDOW_FLAG_SECONDS,
                "flag":               gap > MISSING_WINDOW_FLAG_SECONDS
            })

            if gap > MISSING_WINDOW_FLAG_SECONDS:
                self._create_approval_request(
                    request_type="MISSING_WINDOW",
                    window_start=last_ts,
                    window_end=time.time(),
                    error_type="SYSTEM_OFFLINE",
                    detail=f"System was offline for {_fmt_duration(gap)}"
                )

        except Exception as e:
            log_error("STARTUP_GAP_CHECK_ERROR", e)

    # ------------------------------------------------------------------
    # Runtime error monitoring
    # ------------------------------------------------------------------

    def notify_event(self, event_name: str,
                     camera_id: str | None = None) -> None:
        """
        Call from the pipeline whenever a significant event occurs.
        Tracks consecutive error streaks and files requests when thresholds
        are crossed.
        """
        try:
            if event_name in _INPUT_ERROR_EVENTS:
                self._input_error_streak += 1
                self._processing_error_streak = 0

                if self._input_error_streak >= INPUT_ERROR_CONSECUTIVE_THRESHOLD:
                    self._create_approval_request(
                        request_type="REPROCESS_REQUEST",
                        window_start=time.time() - 60,
                        window_end=time.time(),
                        error_type="INPUT_ERROR",
                        detail=(f"{self._input_error_streak} consecutive "
                                f"input errors on camera {camera_id}")
                    )
                    self._input_error_streak = 0   # reset after filing

            elif event_name in _PROCESSING_ERROR_EVENTS:
                self._processing_error_streak += 1
                self._input_error_streak = 0

                if self._processing_error_streak >= PROCESSING_ERROR_CONSECUTIVE_THRESHOLD:
                    self._create_approval_request(
                        request_type="REPROCESS_REQUEST",
                        window_start=time.time() - 60,
                        window_end=time.time(),
                        error_type="PROCESSING_ERROR",
                        detail=(f"{self._processing_error_streak} consecutive "
                                f"processing errors on camera {camera_id}")
                    )
                    self._processing_error_streak = 0
            else:
                # Successful processing resets streaks
                self._input_error_streak      = 0
                self._processing_error_streak = 0

        except Exception as e:
            log_error("MISSING_ENGINE_NOTIFY_ERROR", e)

    # ------------------------------------------------------------------
    # Approval requests
    # ------------------------------------------------------------------

    def _create_approval_request(self,
                                  request_type: str,
                                  window_start: float,
                                  window_end: float,
                                  error_type: str,
                                  detail: str) -> None:
        request = {
            "id":           f"req_{int(time.time())}",
            "request_type": request_type,
            "error_type":   error_type,
            "window_start": window_start,
            "window_start_readable": datetime.fromtimestamp(window_start).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "window_end":   window_end,
            "window_end_readable": datetime.fromtimestamp(window_end).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "detail":       detail,
            "status":       "PENDING",
            "created_at":   time.time(),
            "created_readable": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        with self._lock:
            self._pending_approvals.append(request)
            self._save_approvals()

        log_warn("ADMIN_APPROVAL_REQUIRED", {
            "request_id":   request["id"],
            "request_type": request_type,
            "error_type":   error_type,
            "window":       f"{request['window_start_readable']} → "
                            f"{request['window_end_readable']}",
            "detail":       detail
        })

    def get_pending_approvals(self) -> list[dict]:
        with self._lock:
            return [r for r in self._pending_approvals
                    if r["status"] == "PENDING"]

    def approve(self, request_id: str) -> bool:
        """Mark a request as approved (admin action)."""
        try:
            with self._lock:
                for r in self._pending_approvals:
                    if r["id"] == request_id:
                        r["status"] = "APPROVED"
                        r["approved_at"] = time.time()
                        r["approved_readable"] = datetime.now().strftime(
                            "%Y-%m-%d %H:%M:%S"
                        )
                        self._save_approvals()
                        log_event("APPROVAL_GRANTED", {"request_id": request_id})
                        return True
            log_warn("APPROVAL_ID_NOT_FOUND", {"request_id": request_id})
            return False
        except Exception as e:
            log_error("APPROVAL_ERROR", e, {"request_id": request_id})
            return False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load_approvals(self) -> list:
        if not os.path.exists(APPROVALS_FILE):
            return []
        try:
            with open(APPROVALS_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            log_error("APPROVALS_LOAD_ERROR", e)
            return []

    def _save_approvals(self) -> None:
        try:
            os.makedirs(os.path.dirname(APPROVALS_FILE), exist_ok=True)
            with open(APPROVALS_FILE, "w") as f:
                json.dump(self._pending_approvals, f, indent=2)
        except Exception as e:
            log_error("APPROVALS_SAVE_ERROR", e)


def _fmt_duration(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    return f"{h}h {m}m"