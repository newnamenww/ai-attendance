"""
Stub HRMS API client.
All methods log their payload and return True.
Swap in real HTTP calls when the HRMS API is ready.

Retry logic (3 attempts with delay) is already wired in — just
replace _post() with real requests.post() calls.
"""

import time
import json
from datetime import datetime
from utils.logger import log_event, log_error, log_warn
from config.cooldown_config import HRMS_RETRY_ATTEMPTS, HRMS_RETRY_DELAY_SECONDS


class HRMSClient:

    def __init__(self, base_url: str = "", api_key: str = "",
                 timeout: int = 10, enabled: bool = False):
        self.base_url = base_url
        self.api_key  = api_key
        self.timeout  = timeout
        self.enabled  = enabled
        log_event("HRMS_CLIENT_INIT", {
            "enabled":  enabled,
            "base_url": base_url or "NOT_SET"
        })

    # ------------------------------------------------------------------
    # Public methods (called by EventManager)
    # ------------------------------------------------------------------

    def submit_attendance(self, record: dict) -> bool:
        """Push a finalized attendance record to HRMS."""
        return self._post("/attendance/record", record)

    def mark_entry(self, person_id: str, timestamp: float,
                   camera_id: str, gateway_id: str) -> bool:
        return self._post("/attendance/entry", {
            "person_id":  person_id,
            "timestamp":  timestamp,
            "readable":   _ts_readable(timestamp),
            "camera_id":  camera_id,
            "gateway_id": gateway_id
        })

    def mark_exit(self, person_id: str, timestamp: float,
                  camera_id: str, gateway_id: str) -> bool:
        return self._post("/attendance/exit", {
            "person_id":  person_id,
            "timestamp":  timestamp,
            "readable":   _ts_readable(timestamp),
            "camera_id":  camera_id,
            "gateway_id": gateway_id
        })

    def flag_visitor(self, timestamp: float, camera_id: str) -> bool:
        return self._post("/visitor/flag", {
            "timestamp": timestamp,
            "readable":  _ts_readable(timestamp),
            "camera_id": camera_id
        })

    def submit_reprocess_request(self, window_start: float,
                                  window_end: float,
                                  error_type: str) -> bool:
        return self._post("/admin/reprocess", {
            "window_start":         window_start,
            "window_start_readable": _ts_readable(window_start),
            "window_end":           window_end,
            "window_end_readable":  _ts_readable(window_end),
            "error_type":           error_type
        })

    # ------------------------------------------------------------------
    # Internal transport (stub)
    # ------------------------------------------------------------------

    def _post(self, endpoint: str, payload: dict) -> bool:
        if not self.enabled:
            # Log as if we sent it — easy to verify during development
            log_event("HRMS_STUB_CALL", {
                "endpoint": endpoint,
                "payload":  payload
            })
            return True

        url = self.base_url.rstrip("/") + endpoint

        for attempt in range(1, HRMS_RETRY_ATTEMPTS + 1):
            try:
                # --- Replace this block with real HTTP call ---
                # import requests
                # resp = requests.post(
                #     url,
                #     json=payload,
                #     headers={"X-API-Key": self.api_key},
                #     timeout=self.timeout
                # )
                # resp.raise_for_status()
                # log_event("HRMS_CALL_SUCCESS", {"endpoint": endpoint})
                # return True
                # ----------------------------------------------

                # Stub: pretend it succeeded
                log_event("HRMS_CALL_STUB", {
                    "endpoint": endpoint,
                    "attempt":  attempt
                })
                return True

            except Exception as e:
                log_error("HRMS_CALL_ERROR", e, {
                    "endpoint": endpoint,
                    "attempt":  attempt,
                    "url":      url
                })
                if attempt < HRMS_RETRY_ATTEMPTS:
                    time.sleep(HRMS_RETRY_DELAY_SECONDS)

        log_warn("HRMS_ALL_RETRIES_FAILED", {"endpoint": endpoint})
        return False


def _ts_readable(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")