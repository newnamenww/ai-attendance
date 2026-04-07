"""
Manages two things:

1. Crossing cooldown — prevents duplicate ENTRY/EXIT events for the
   same person+gateway within a configurable window.

2. Pending crossing buffer — if a track is lost while inside a gateway
   approach zone, holds a pending event for a short window in case the
   track re-appears on the other side (handles occlusion mid-crossing).

Thread-safe. One global instance shared across all streams.
"""

import time
from threading import Lock
from utils.logger import log_event, log_error, log_debug
from config.cooldown_config import (
    ENTRY_COOLDOWN_SECONDS,
    EXIT_COOLDOWN_SECONDS,
    PENDING_CROSSING_HOLD_SECONDS,
)


class SessionManager:

    def __init__(self):
        # cooldown store: (person_id, gateway_id, event_type) → last_fired_ts
        self._cooldowns: dict[tuple, float] = {}

        # pending crossings: track_key → {event, expires_at}
        self._pending: dict[str, dict] = {}

        self._lock = Lock()
        log_event("SESSION_MANAGER_INIT")

    # ------------------------------------------------------------------
    # Cooldown logic
    # ------------------------------------------------------------------

    def is_on_cooldown(self, person_id: str,
                       gateway_id: str,
                       event_type: str) -> bool:
        """
        Returns True if this person+gateway+type fired recently and
        should be suppressed.
        """
        key = (person_id, gateway_id, event_type)
        cooldown = (ENTRY_COOLDOWN_SECONDS if event_type == "ENTRY"
                    else EXIT_COOLDOWN_SECONDS)
        try:
            with self._lock:
                last = self._cooldowns.get(key)
                if last is None:
                    return False
                return (time.time() - last) < cooldown
        except Exception as e:
            log_error("COOLDOWN_CHECK_ERROR", e, {
                "person_id": person_id,
                "gateway_id": gateway_id,
                "event_type": event_type
            })
            return False

    def record_firing(self, person_id: str,
                      gateway_id: str,
                      event_type: str) -> None:
        """Record that an event just fired, starting its cooldown."""
        key = (person_id, gateway_id, event_type)
        try:
            with self._lock:
                self._cooldowns[key] = time.time()
            log_debug("COOLDOWN_STARTED", {
                "person_id":  person_id,
                "gateway_id": gateway_id,
                "event_type": event_type
            })
        except Exception as e:
            log_error("COOLDOWN_RECORD_ERROR", e)

    # ------------------------------------------------------------------
    # Pending crossing buffer
    # ------------------------------------------------------------------

    def add_pending(self, track_key: str, event: dict) -> None:
        """
        Store a pending crossing for a track that was lost near a gateway.
        The event will be held for PENDING_CROSSING_HOLD_SECONDS.
        """
        try:
            with self._lock:
                self._pending[track_key] = {
                    "event":      event,
                    "expires_at": time.time() + PENDING_CROSSING_HOLD_SECONDS
                }
            log_event("PENDING_CROSSING_ADDED", {
                "track_key":  track_key,
                "event_type": event.get("event_type"),
                "gateway_id": event.get("gateway_id")
            })
        except Exception as e:
            log_error("PENDING_ADD_ERROR", e, {"track_key": track_key})

    def pop_pending(self, track_key: str) -> dict | None:
        """
        Retrieve and remove a pending crossing for a track that just
        re-appeared. Returns None if expired or not found.
        """
        try:
            with self._lock:
                entry = self._pending.get(track_key)
                if entry is None:
                    return None
                if time.time() > entry["expires_at"]:
                    del self._pending[track_key]
                    log_debug("PENDING_CROSSING_EXPIRED", {"track_key": track_key})
                    return None
                del self._pending[track_key]
                return entry["event"]
        except Exception as e:
            log_error("PENDING_POP_ERROR", e, {"track_key": track_key})
            return None

    def expire_pending(self) -> None:
        """
        Purge all expired pending crossings.
        Call this periodically (e.g. once per second) to keep memory clean.
        """
        try:
            now = time.time()
            with self._lock:
                expired = [k for k, v in self._pending.items()
                           if now > v["expires_at"]]
                for k in expired:
                    del self._pending[k]
            if expired:
                log_debug("PENDING_CROSSINGS_PURGED", {"count": len(expired)})
        except Exception as e:
            log_error("PENDING_EXPIRE_ERROR", e)

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def stats(self) -> dict:
        with self._lock:
            return {
                "active_cooldowns": len(self._cooldowns),
                "pending_crossings": len(self._pending)
            }