"""
Determines whether a tracked person has crossed a gateway and in which
direction (ENTRY or EXIT).

Supports two modes per gateway (set in system_config.json):

  1. fullframe  — default for angled CCTV cameras.
     Uses the person's centroid trajectory across the full frame.
     entry_direction options: "left_to_right" | "right_to_left" |
                              "top_to_bottom" | "bottom_to_top"

  2. line       — explicit crossing line defined in config.
     entry_direction: "left" | "right" (which side of the line is ENTRY side)
     line: {"x1": int, "y1": int, "x2": int, "y2": int}

Both modes require a minimum centroid displacement to avoid jitter triggers.
"""

from collections import deque
from utils.logger import log_event, log_error, log_debug
from config.cooldown_config import (
    DIRECTION_MIN_DISPLACEMENT_PX,
    DIRECTION_HISTORY_FRAMES,
    FULLFRAME_EDGE_ZONE_FRACTION,
    GATEWAY_APPROACH_ZONE_PX,
)


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def _centroid(bbox: list[int]) -> tuple[float, float]:
    """Return (cx, cy) from [x1, y1, x2, y2]."""
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def _sign_of_cross(lx1, ly1, lx2, ly2, px, py) -> float:
    """
    Cross product sign to determine which side of a line a point is on.
    Positive = left side; Negative = right side.
    """
    return (lx2 - lx1) * (py - ly1) - (ly2 - ly1) * (px - lx1)


# ---------------------------------------------------------------------------
# Per-track centroid history
# ---------------------------------------------------------------------------

class _TrackHistory:
    def __init__(self):
        self.centroids: deque = deque(maxlen=DIRECTION_HISTORY_FRAMES)

    def add(self, cx: float, cy: float):
        self.centroids.append((cx, cy))

    def displacement_vector(self) -> tuple[float, float] | None:
        """
        Returns (dx, dy) between the oldest and newest centroid.
        Returns None if fewer than 2 points exist.
        """
        if len(self.centroids) < 2:
            return None
        oldest = self.centroids[0]
        newest = self.centroids[-1]
        return (newest[0] - oldest[0], newest[1] - oldest[1])

    def latest(self) -> tuple[float, float] | None:
        if not self.centroids:
            return None
        return self.centroids[-1]

    def previous(self) -> tuple[float, float] | None:
        if len(self.centroids) < 2:
            return None
        return self.centroids[-2]


# ---------------------------------------------------------------------------
# GatewayManager
# ---------------------------------------------------------------------------

class GatewayManager:
    """
    One instance per camera stream.
    Maintains centroid histories per track and detects crossings.
    """

    def __init__(self, camera_id: str, gateways: list[dict],
                 frame_width: int = 640, frame_height: int = 480):
        self.camera_id = camera_id
        self.gateways = gateways
        self.frame_w = frame_width
        self.frame_h = frame_height

        # track_id → _TrackHistory
        self._histories: dict[str, _TrackHistory] = {}

        log_event("GATEWAY_MANAGER_INIT", {
            "camera_id": camera_id,
            "gateways": [g["gateway_id"] for g in gateways],
            "frame_size": f"{frame_width}x{frame_height}"
        })

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update_frame_size(self, width: int, height: int) -> None:
        """Call once the first real frame arrives to set actual dimensions."""
        self.frame_w = width
        self.frame_h = height

    def update(self, track_id: str, bbox: list[int]) -> list[dict]:
        """
        Update centroid history for a track and check all gateways.

        Returns a list of crossing events (usually 0 or 1):
            [{
                "event_type":  "ENTRY" | "EXIT",
                "gateway_id":  str,
                "camera_id":   str,
                "track_id":    str,
                "direction":   str,   # e.g. "left_to_right"
            }, ...]
        """
        try:
            cx, cy = _centroid(bbox)

            if track_id not in self._histories:
                self._histories[track_id] = _TrackHistory()

            history = self._histories[track_id]
            history.add(cx, cy)

            crossings = []
            for gw in self.gateways:
                result = self._check_gateway(track_id, history, gw)
                if result:
                    crossings.append(result)

            return crossings

        except Exception as e:
            log_error("GATEWAY_UPDATE_ERROR", e, {
                "camera_id": self.camera_id,
                "track_id": track_id
            })
            return []

    def remove_track(self, track_id: str) -> None:
        """Clean up history when a track is lost."""
        self._histories.pop(track_id, None)

    def is_approaching_gateway(self, track_id: str, bbox: list[int]) -> bool:
        """
        Returns True if the track's centroid is within the approach zone
        of any gateway line. Used by the pending crossing buffer.
        """
        try:
            cx, cy = _centroid(bbox)
            for gw in self.gateways:
                if gw.get("mode") == "line":
                    line = gw["line"]
                    dist = self._point_to_line_dist(
                        cx, cy,
                        line["x1"], line["y1"],
                        line["x2"], line["y2"]
                    )
                    if dist <= GATEWAY_APPROACH_ZONE_PX:
                        return True
                else:
                    # fullframe: approaching either edge
                    edge_zone_w = self.frame_w * FULLFRAME_EDGE_ZONE_FRACTION
                    edge_zone_h = self.frame_h * FULLFRAME_EDGE_ZONE_FRACTION
                    if (cx < edge_zone_w or cx > self.frame_w - edge_zone_w
                            or cy < edge_zone_h or cy > self.frame_h - edge_zone_h):
                        return True
        except Exception as e:
            log_error("GATEWAY_APPROACH_CHECK_ERROR", e)
        return False

    # ------------------------------------------------------------------
    # Internal: per-gateway crossing check
    # ------------------------------------------------------------------

    def _check_gateway(self, track_id: str,
                       history: _TrackHistory,
                       gateway: dict) -> dict | None:
        mode = gateway.get("mode", "fullframe")

        if mode == "line":
            return self._check_line_gateway(track_id, history, gateway)
        else:
            return self._check_fullframe_gateway(track_id, history, gateway)

    # ---- fullframe mode ----

    def _check_fullframe_gateway(self, track_id: str,
                                  history: _TrackHistory,
                                  gateway: dict) -> dict | None:
        """
        Detects crossing based on trajectory across the full frame.
        Uses the displacement vector to infer direction.
        Fires when the centroid crosses the midpoint of the frame.
        """
        disp = history.displacement_vector()
        if disp is None:
            return None

        dx, dy = disp
        total_disp = (dx**2 + dy**2) ** 0.5

        if total_disp < DIRECTION_MIN_DISPLACEMENT_PX:
            return None   # not enough movement — jitter or stationary

        entry_dir = gateway.get("entry_direction", "left_to_right")

        # Has the centroid crossed the frame midline this step?
        prev = history.previous()
        curr = history.latest()
        if prev is None or curr is None:
            return None

        mid_x = self.frame_w / 2.0
        mid_y = self.frame_h / 2.0

        crossing = None
        direction_label = None

        if entry_dir in ("left_to_right", "right_to_left"):
            # Horizontal crossing — did centroid cross mid_x?
            if prev[0] < mid_x <= curr[0]:
                direction_label = "left_to_right"
                crossing = "ENTRY" if entry_dir == "left_to_right" else "EXIT"
            elif prev[0] >= mid_x > curr[0]:
                direction_label = "right_to_left"
                crossing = "ENTRY" if entry_dir == "right_to_left" else "EXIT"

        elif entry_dir in ("top_to_bottom", "bottom_to_top"):
            # Vertical crossing — did centroid cross mid_y?
            if prev[1] < mid_y <= curr[1]:
                direction_label = "top_to_bottom"
                crossing = "ENTRY" if entry_dir == "top_to_bottom" else "EXIT"
            elif prev[1] >= mid_y > curr[1]:
                direction_label = "bottom_to_top"
                crossing = "ENTRY" if entry_dir == "bottom_to_top" else "EXIT"

        if crossing is None:
            return None

        log_debug("GATEWAY_CROSSING_DETECTED", {
            "camera_id":  self.camera_id,
            "track_id":   track_id,
            "gateway_id": gateway["gateway_id"],
            "type":       crossing,
            "direction":  direction_label
        })

        return {
            "event_type": crossing,
            "gateway_id": gateway["gateway_id"],
            "camera_id":  self.camera_id,
            "track_id":   track_id,
            "direction":  direction_label
        }

    # ---- line mode ----

    def _check_line_gateway(self, track_id: str,
                             history: _TrackHistory,
                             gateway: dict) -> dict | None:
        """
        Detects crossing of an explicit line defined by (x1,y1)→(x2,y2).
        entry_side: "left" | "right" (which side of the line is ENTRY side).
        """
        prev = history.previous()
        curr = history.latest()
        if prev is None or curr is None:
            return None

        disp_x = curr[0] - prev[0]
        disp_y = curr[1] - prev[1]
        if (disp_x**2 + disp_y**2) ** 0.5 < DIRECTION_MIN_DISPLACEMENT_PX:
            return None

        line = gateway.get("line", {})
        try:
            lx1, ly1 = line["x1"], line["y1"]
            lx2, ly2 = line["x2"], line["y2"]
        except KeyError as e:
            log_error("GATEWAY_LINE_CONFIG_ERROR", e, {
                "gateway_id": gateway.get("gateway_id"),
                "camera_id": self.camera_id
            })
            return None

        sign_prev = _sign_of_cross(lx1, ly1, lx2, ly2, prev[0], prev[1])
        sign_curr = _sign_of_cross(lx1, ly1, lx2, ly2, curr[0], curr[1])

        # Crossing detected if signs differ (centroid moved across the line)
        if sign_prev == 0 or sign_curr == 0:
            return None   # exactly on the line — skip to avoid double-fire
        if (sign_prev > 0) == (sign_curr > 0):
            return None   # same side — no crossing

        entry_side = gateway.get("entry_side", "left")
        # left = positive cross-product side, right = negative
        if sign_prev > 0:
            direction_label = "right_to_left"
            crossing = "ENTRY" if entry_side == "right" else "EXIT"
        else:
            direction_label = "left_to_right"
            crossing = "ENTRY" if entry_side == "left" else "EXIT"

        log_debug("LINE_CROSSING_DETECTED", {
            "camera_id":  self.camera_id,
            "track_id":   track_id,
            "gateway_id": gateway["gateway_id"],
            "type":       crossing,
            "direction":  direction_label
        })

        return {
            "event_type": crossing,
            "gateway_id": gateway["gateway_id"],
            "camera_id":  self.camera_id,
            "track_id":   track_id,
            "direction":  direction_label
        }

    # ------------------------------------------------------------------
    # Geometry utility
    # ------------------------------------------------------------------

    @staticmethod
    def _point_to_line_dist(px, py, lx1, ly1, lx2, ly2) -> float:
        """Perpendicular distance from point (px,py) to line segment."""
        line_len = ((lx2 - lx1)**2 + (ly2 - ly1)**2) ** 0.5
        if line_len == 0:
            return ((px - lx1)**2 + (py - ly1)**2) ** 0.5
        t = ((px - lx1) * (lx2 - lx1) + (py - ly1) * (ly2 - ly1)) / (line_len**2)
        t = max(0.0, min(1.0, t))
        proj_x = lx1 + t * (lx2 - lx1)
        proj_y = ly1 + t * (ly2 - ly1)
        return ((px - proj_x)**2 + (py - proj_y)**2) ** 0.5