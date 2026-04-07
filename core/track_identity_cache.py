"""
Per-track rolling embedding buffer with weighted majority-vote identity.

Each active track maintains:
  - A rolling buffer of the last N embeddings
  - A frame counter to sample every K frames
  - A resolved identity (with confidence) based on weighted majority vote
  - The last known identity (retained when face is briefly lost)

The cache for ALL tracks is flushed at end-of-day (midnight by default)
to prevent storage overhead. See DAILY_CACHE_FLUSH_HOUR in cooldown_config.
"""

import time
from collections import deque
from datetime import datetime
from threading import Lock

import numpy as np

from utils.logger import log_event, log_error, log_debug
from config.cooldown_config import (
    TRACK_EMBEDDING_BUFFER_SIZE,
    TRACK_EMBEDDING_SAMPLE_EVERY_N_FRAMES,
    TRACK_EMBEDDING_WEIGHT_DECAY,
    DAILY_CACHE_FLUSH_HOUR,
)


class TrackBuffer:
    """Buffer for a single track's embeddings and resolved identity."""

    def __init__(self, track_id):
        self.track_id = track_id
        # Each entry: {"embedding": np.ndarray, "ts": float, "match": dict}
        self.entries: deque = deque(maxlen=TRACK_EMBEDDING_BUFFER_SIZE)
        self.frame_counter: int = 0
        self.last_identity: dict | None = None   # retained when face lost
        self.confirmed_identity: dict | None = None
        self.confirmation_count: int = 0
        self.created_at: float = time.time()

    def should_sample(self) -> bool:
        self.frame_counter += 1
        return (self.frame_counter % TRACK_EMBEDDING_SAMPLE_EVERY_N_FRAMES) == 0

    def add(self, embedding: np.ndarray, match: dict) -> None:
        self.entries.append({
            "embedding": embedding,
            "match":     match,
            "ts":        time.time()
        })

    def resolve_identity(self) -> dict | None:
        """
        Weighted majority vote across buffered matches.
        More recent entries get higher weight (exponential decay).
        Returns the winning match dict or None if buffer is empty.
        """
        if not self.entries:
            return self.last_identity   # retain last known

        scores: dict[str, float] = {}   # person_id → weighted score sum
        n = len(self.entries)

        for i, entry in enumerate(self.entries):
            match = entry["match"]
            if match.get("status") != "MATCH":
                continue

            person_id = match["person_id"]
            raw_score = match.get("score", 0.0)

            # Most recent entry = index n-1 → weight = 1.0
            # Older entries decay by TRACK_EMBEDDING_WEIGHT_DECAY per step back
            age = (n - 1) - i
            weight = (TRACK_EMBEDDING_WEIGHT_DECAY ** age) * raw_score

            scores[person_id] = scores.get(person_id, 0.0) + weight

        if not scores:
            return self.last_identity   # all buffer entries were UNKNOWN

        best_person = max(scores, key=lambda k: scores[k])
        best_weight = scores[best_person]

        # Normalise weight back to a 0-1 confidence proxy
        total = sum(scores.values()) or 1.0
        confidence = round(best_weight / total, 4)

        resolved = {
            "status":     "MATCH",
            "person_id":  best_person,
            "score":      confidence,
            "vote_count": len(self.entries),
        }

        self.last_identity = resolved
        return resolved


class TrackIdentityCache:
    """
    Global registry of per-track buffers.
    One instance is shared across all streams via the Orchestrator.
    Thread-safe.
    """

    def __init__(self):
        self._buffers: dict[str, TrackBuffer] = {}
        self._lock = Lock()
        self._last_flush_day: int = -1   # track day-of-year for midnight flush
        log_event("TRACK_IDENTITY_CACHE_INIT")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_or_create(self, track_key: str) -> TrackBuffer:
        """
        track_key = f"{camera_id}_{track_id}" for uniqueness across streams.
        """
        with self._lock:
            if track_key not in self._buffers:
                self._buffers[track_key] = TrackBuffer(track_key)
                log_debug("TRACK_BUFFER_CREATED", {"track_key": track_key})
            return self._buffers[track_key]

    def update(self,
               track_key: str,
               embedding: np.ndarray | None,
               match: dict) -> dict | None:
        """
        Called each frame for a confirmed track.
        - If embedding is available → add to buffer if it's a sample frame
        - Always resolve and return the current identity
        """
        buf = self.get_or_create(track_key)

        try:
            if embedding is not None and buf.should_sample():
                buf.add(embedding, match)

            identity = buf.resolve_identity()
            return identity

        except Exception as e:
            log_error("TRACK_CACHE_UPDATE_ERROR", e, {"track_key": track_key})
            return buf.last_identity

    def remove(self, track_key: str) -> None:
        """Remove a track buffer when the track is lost."""
        with self._lock:
            if track_key in self._buffers:
                del self._buffers[track_key]
                log_debug("TRACK_BUFFER_REMOVED", {"track_key": track_key})

    def flush_if_midnight(self) -> None:
        """
        Call this once per processing loop iteration.
        Flushes all track buffers at DAILY_CACHE_FLUSH_HOUR to prevent
        overnight storage overhead.
        """
        now = datetime.now()
        today = now.timetuple().tm_yday   # day of year

        if (now.hour == DAILY_CACHE_FLUSH_HOUR
                and today != self._last_flush_day):
            self._flush_all()
            self._last_flush_day = today

    def _flush_all(self) -> None:
        with self._lock:
            count = len(self._buffers)
            self._buffers.clear()
        log_event("TRACK_CACHE_DAILY_FLUSH", {
            "tracks_cleared": count,
            "flush_hour": DAILY_CACHE_FLUSH_HOUR
        })

    def active_track_count(self) -> int:
        with self._lock:
            return len(self._buffers)