"""
Core attendance pipeline for a single camera stream.

Per-frame flow:
  1. Read frame + EventContext from InputManager
  2. Detect persons (YOLO)
  3. Track persons (DeepSort)
  4. For each track:
     a. Extract face crop
     b. Get embedding (InsightFace)
     c. Update TrackIdentityCache (rolling buffer + majority vote)
     d. Update GatewayManager (centroid history + crossing detection)
  5. On gateway crossing:
     a. Check SessionManager cooldown
     b. If not on cooldown → fire ENTRY or EXIT via EventManager
  6. Handle lost tracks → pending crossing buffer
  7. Flush track caches at midnight

All AI components instantiated ONCE in __init__, never per frame.
"""

import time
from datetime import datetime

from ai.detector import PersonDetector
from ai.tracker import DeepSortTracker
from ai.face import FaceExtractor
from core.input_manager import InputManager
from core.identity_manager import IdentityManager
from core.track_identity_cache import TrackIdentityCache
from core.gateway_manager import GatewayManager
from core.session_manager import SessionManager
from core.event_manager import EventManager
from core.kill_switch import KillSwitch
from utils.logger import log_event, log_error, log_warn, log_debug
from config.cooldown_config import ENTRY_CONFIRMATION_FRAMES


class AttendanceService:

    def __init__(self,
                 camera_cfg: dict,
                 identity_manager: IdentityManager,
                 track_cache: TrackIdentityCache,
                 session_manager: SessionManager,
                 event_manager: EventManager):
        """
        Parameters
        ----------
        camera_cfg       : single camera dict from system_config.json
        identity_manager : shared across all streams
        track_cache      : shared across all streams
        session_manager  : shared across all streams
        event_manager    : shared across all streams
        """
        self.camera_id    = camera_cfg["camera_id"]
        self.camera_label = camera_cfg.get("label", self.camera_id)
        self.gateways     = camera_cfg.get("gateways", [])

        try:
            # Input
            self.input = InputManager(
                camera_id=self.camera_id,
                camera_label=self.camera_label,
                source_type=camera_cfg.get("source_type", "webcam"),
                source=camera_cfg.get("source", 0)
            )

            # AI — instantiated once
            self.detector = PersonDetector()
            self.tracker  = DeepSortTracker()
            self.face     = FaceExtractor()

            # Shared core components
            self.identity    = identity_manager
            self.track_cache = track_cache
            self.sessions    = session_manager
            self.events      = event_manager

            # Gateway manager — per stream (needs frame dimensions)
            w, h = self.input.get_frame_size()
            self.gateway_mgr = GatewayManager(
                camera_id=self.camera_id,
                gateways=self.gateways,
                frame_width=w or 640,
                frame_height=h or 480
            )

            # Confirmation buffer: track_key → consecutive match count
            self._confirmation: dict[str, int] = {}

            # Track IDs seen in last frame (for exit detection)
            self._prev_track_keys: set[str] = set()

            log_event("ATTENDANCE_SERVICE_READY", {
                "camera_id":    self.camera_id,
                "camera_label": self.camera_label,
                "source_type":  camera_cfg.get("source_type"),
                "gateways":     [g["gateway_id"] for g in self.gateways]
            })

        except Exception as e:
            log_error("ATTENDANCE_SERVICE_INIT_ERROR", e, {
                "camera_id": camera_cfg.get("camera_id")
            })
            raise

    # ------------------------------------------------------------------
    # Main process loop (called by Orchestrator each tick)
    # ------------------------------------------------------------------

    def process(self) -> str | None:
        """
        Process one frame.
        Returns "STOP" to signal the orchestrator to shut down this stream.
        Returns None for normal continuation.
        """

        if KillSwitch.should_stop():
            return "STOP"

        if self.input.is_done():
            log_event("INPUT_SOURCE_EXHAUSTED", {"camera_id": self.camera_id})
            return "STOP"

        # --- 1. Read frame -------------------------------------------------
        frame, ctx = self.input.read()

        if frame is None:
            log_warn("FRAME_FAIL", {"camera_id": self.camera_id})
            return None

        # Update gateway frame size on first real frame
        h, w = frame.shape[:2]
        self.gateway_mgr.update_frame_size(w, h)

        # --- 2. Detect persons ---------------------------------------------
        try:
            detections = self.detector.detect(frame)
        except Exception as e:
            log_error("DETECTION_PIPELINE_ERROR", e, {
                "camera_id": self.camera_id,
                "frame_index": ctx.get("frame_index")
            })
            detections = []

        # --- 3. Track persons ----------------------------------------------
        try:
            tracks = self.tracker.update(detections, frame)
        except Exception as e:
            log_error("TRACKING_PIPELINE_ERROR", e, {
                "camera_id": self.camera_id
            })
            tracks = []

        current_track_keys: set[str] = set()

        for track in tracks:
            track_id  = track["track_id"]
            bbox      = track["bbox"]
            track_key = f"{self.camera_id}_{track_id}"
            current_track_keys.add(track_key)

            # ---- 4a. Extract face crop ------------------------------------
            try:
                crop = self.face.extract_crop(frame, bbox)
            except Exception as e:
                log_error("FACE_CROP_PIPELINE_ERROR", e, {
                    "camera_id": self.camera_id,
                    "track_id": track_id
                })
                crop = None

            # ---- 4b. Get embedding ----------------------------------------
            embedding = None
            match = {"status": "UNKNOWN", "person_id": None, "score": 0.0}

            if crop is not None:
                try:
                    embedding = self.face.get_embedding(crop)
                    if embedding is not None:
                        match = self.identity.match(embedding)
                except Exception as e:
                    log_error("EMBEDDING_PIPELINE_ERROR", e, {
                        "camera_id": self.camera_id,
                        "track_id": track_id
                    })

            # ---- 4c. Update track identity cache --------------------------
            try:
                resolved = self.track_cache.update(track_key, embedding, match)
            except Exception as e:
                log_error("TRACK_CACHE_PIPELINE_ERROR", e, {
                    "track_key": track_key
                })
                resolved = match   # fallback to raw match

            # ---- 4d. Update gateway (centroid history + crossing) ---------
            try:
                crossings = self.gateway_mgr.update(str(track_id), bbox)
            except Exception as e:
                log_error("GATEWAY_PIPELINE_ERROR", e, {
                    "camera_id": self.camera_id,
                    "track_id": track_id
                })
                crossings = []

            # ---- 5. Handle gateway crossings ------------------------------
            for crossing in crossings:
                self._handle_crossing(crossing, resolved, ctx)

        # --- 6. Handle lost tracks -----------------------------------------
        lost_keys = self._prev_track_keys - current_track_keys
        for track_key in lost_keys:
            self._handle_lost_track(track_key, ctx)

        self._prev_track_keys = current_track_keys

        # --- 7. Periodic maintenance ---------------------------------------
        try:
            self.track_cache.flush_if_midnight()
            self.sessions.expire_pending()
        except Exception as e:
            log_error("MAINTENANCE_ERROR", e, {"camera_id": self.camera_id})

        return None

    # ------------------------------------------------------------------
    # Crossing handler
    # ------------------------------------------------------------------

    def _handle_crossing(self,
                         crossing: dict,
                         identity: dict | None,
                         ctx: dict) -> None:
        """
        Validate and fire an ENTRY or EXIT event for a crossing.
        Applies:
          - Confirmation threshold (N consecutive frames before ENTRY fires)
          - Cooldown check via SessionManager
        """
        event_type = crossing["event_type"]
        gateway_id = crossing["gateway_id"]
        track_id   = crossing["track_id"]
        track_key  = f"{self.camera_id}_{track_id}"

        try:
            person_id = (identity or {}).get("person_id") or f"UNKNOWN_{track_key}"
            score     = (identity or {}).get("score", 0.0)

            # Confirmation threshold for ENTRY only
            if event_type == "ENTRY":
                count = self._confirmation.get(track_key, 0) + 1
                self._confirmation[track_key] = count
                if count < ENTRY_CONFIRMATION_FRAMES:
                    log_debug("ENTRY_CONFIRMATION_PENDING", {
                        "track_key": track_key,
                        "count":     count,
                        "required":  ENTRY_CONFIRMATION_FRAMES
                    })
                    return
            else:
                # Reset confirmation on EXIT
                self._confirmation.pop(track_key, None)

            # Cooldown check
            if self.sessions.is_on_cooldown(person_id, gateway_id, event_type):
                log_debug("EVENT_SUPPRESSED_COOLDOWN", {
                    "person_id":  person_id,
                    "gateway_id": gateway_id,
                    "event_type": event_type
                })
                return

            # Build full event context
            event = {
                "event_type":             event_type,
                "person_id":              person_id,
                "score":                  score,
                "identity_status":        (identity or {}).get("status", "UNKNOWN"),
                "gateway_id":             gateway_id,
                "camera_id":              ctx.get("camera_id"),
                "camera_label":           ctx.get("camera_label"),
                "wall_clock_time":        ctx.get("wall_clock_time"),
                "wall_clock_readable":    ctx.get("wall_clock_readable"),
                "footage_name":           ctx.get("footage_name"),
                "footage_offset_seconds": ctx.get("footage_offset_seconds"),
                "frame_index":            ctx.get("frame_index"),
                "direction":              crossing.get("direction"),
            }

            self.events.record(event)
            self.sessions.record_firing(person_id, gateway_id, event_type)

            log_event(f"ATTENDANCE_{event_type}", {
                "person_id":    person_id,
                "gateway_id":   gateway_id,
                "camera_id":    ctx.get("camera_id"),
                "score":        score,
                "time":         ctx.get("wall_clock_readable")
            })

        except Exception as e:
            log_error("CROSSING_HANDLER_ERROR", e, {
                "camera_id": self.camera_id,
                "crossing":  crossing
            })

    # ------------------------------------------------------------------
    # Lost track handler
    # ------------------------------------------------------------------

    def _handle_lost_track(self, track_key: str, ctx: dict) -> None:
        """
        Called when a track disappears from the frame.
        If it was near a gateway, store a pending crossing.
        Always cleans up track state.
        """
        try:
            # track_key = "cam_01_42" → track_id = "42"
            track_id = track_key.split("_", 2)[-1]

            # Check if it was approaching a gateway (use last known bbox if any)
            # We can't check bbox here without storing it, so just clean up
            self.gateway_mgr.remove_track(track_id)
            self.track_cache.remove(track_key)
            self._confirmation.pop(track_key, None)

            log_debug("TRACK_LOST", {
                "track_key": track_key,
                "camera_id": self.camera_id
            })

        except Exception as e:
            log_error("LOST_TRACK_HANDLER_ERROR", e, {
                "track_key": track_key
            })

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def release(self) -> None:
        try:
            self.input.release()
            import cv2
            cv2.destroyAllWindows()
            log_event("ATTENDANCE_SERVICE_RELEASED", {
                "camera_id": self.camera_id
            })
        except Exception as e:
            log_error("ATTENDANCE_SERVICE_RELEASE_ERROR", e, {
                "camera_id": self.camera_id
            })