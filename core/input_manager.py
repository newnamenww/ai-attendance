"""
Unified input source abstraction.

Supported source types:
  - "webcam"       → cv2.VideoCapture(int)
  - "video"        → cv2.VideoCapture(filepath)
  - "rtsp"         → cv2.VideoCapture(rtsp_url)
  - "image"        → single image, read once
  - "image_folder" → reads images from directory one by one

Every read() returns (frame, EventContext) where EventContext carries
camera metadata for the Event Manager:
    {
        "camera_id":              str,
        "camera_label":           str,
        "source_type":            str,
        "source":                 str | int,
        "wall_clock_time":        float,   ← always present
        "wall_clock_readable":    str,
        "footage_name":           str | None,
        "footage_offset_seconds": float | None,   ← for video files
        "frame_index":            int
    }
"""

import os
import time
import glob
from datetime import datetime

import cv2
import numpy as np

from utils.logger import log_event, log_error, log_warn


class InputManager:

    def __init__(self,
                 camera_id: str = "cam_01",
                 camera_label: str = "Camera",
                 source_type: str = "webcam",
                 source: int | str = 0):
        self.camera_id = camera_id
        self.camera_label = camera_label
        self.source_type = source_type
        self.source = source

        self._cap: cv2.VideoCapture | None = None
        self._image_paths: list[str] = []
        self._image_index: int = 0
        self._frame_index: int = 0
        self._done: bool = False

        self._init_source()

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    def _init_source(self) -> None:
        try:
            if self.source_type == "webcam":
                self._cap = cv2.VideoCapture(int(self.source))
                if not self._cap.isOpened():
                    raise RuntimeError(
                        f"Cannot open webcam index {self.source}"
                    )
                log_event("INPUT_WEBCAM_OPENED", {
                    "camera_id": self.camera_id,
                    "index": self.source
                })

            elif self.source_type in ("video", "rtsp"):
                self._cap = cv2.VideoCapture(str(self.source))
                if not self._cap.isOpened():
                    raise RuntimeError(
                        f"Cannot open {self.source_type} source: {self.source}"
                    )
                log_event("INPUT_SOURCE_OPENED", {
                    "camera_id":   self.camera_id,
                    "source_type": self.source_type,
                    "source":      str(self.source)
                })

            elif self.source_type == "image":
                if not os.path.isfile(str(self.source)):
                    raise FileNotFoundError(
                        f"Image not found: {self.source}"
                    )
                self._image_paths = [str(self.source)]
                log_event("INPUT_IMAGE_LOADED", {
                    "camera_id": self.camera_id,
                    "path": str(self.source)
                })

            elif self.source_type == "image_folder":
                exts = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")
                paths = []
                for ext in exts:
                    paths.extend(
                        glob.glob(os.path.join(str(self.source), ext))
                    )
                paths.sort()
                if not paths:
                    raise FileNotFoundError(
                        f"No images found in folder: {self.source}"
                    )
                self._image_paths = paths
                log_event("INPUT_IMAGE_FOLDER_LOADED", {
                    "camera_id": self.camera_id,
                    "folder":    str(self.source),
                    "count":     len(paths)
                })

            else:
                raise ValueError(
                    f"Unknown source_type: {self.source_type}. "
                    "Valid: webcam | video | rtsp | image | image_folder"
                )

        except Exception as e:
            log_error("INPUT_INIT_ERROR", e, {
                "camera_id":   self.camera_id,
                "source_type": self.source_type,
                "source":      str(self.source)
            })
            raise

    # ------------------------------------------------------------------
    # Frame reading
    # ------------------------------------------------------------------

    def read(self) -> tuple[np.ndarray | None, dict | None]:
        """
        Returns (frame, event_context) or (None, None) on failure/end.
        """
        if self._done:
            return None, None

        try:
            if self.source_type in ("webcam", "video", "rtsp"):
                return self._read_cap()
            else:
                return self._read_image()

        except Exception as e:
            log_error("INPUT_READ_ERROR", e, {"camera_id": self.camera_id})
            return None, None

    def _read_cap(self) -> tuple[np.ndarray | None, dict | None]:
        if self._cap is None:
            return None, None

        ret, frame = self._cap.read()

        if not ret or frame is None:
            if self.source_type == "video":
                log_event("INPUT_VIDEO_ENDED", {"camera_id": self.camera_id})
                self._done = True
            else:
                log_warn("INPUT_FRAME_FAIL", {"camera_id": self.camera_id})
            return None, None

        self._frame_index += 1

        offset = None
        footage_name = None

        if self.source_type == "video":
            offset = self._cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            footage_name = os.path.basename(str(self.source))

        return frame, self._build_context(footage_name, offset)

    def _read_image(self) -> tuple[np.ndarray | None, dict | None]:
        if self._image_index >= len(self._image_paths):
            self._done = True
            log_event("INPUT_IMAGE_SEQUENCE_DONE", {
                "camera_id": self.camera_id
            })
            return None, None

        path = self._image_paths[self._image_index]
        self._image_index += 1
        self._frame_index += 1

        frame = cv2.imread(path)
        if frame is None:
            log_warn("INPUT_IMAGE_READ_FAIL", {
                "camera_id": self.camera_id,
                "path": path
            })
            return None, None

        footage_name = os.path.basename(path)
        return frame, self._build_context(footage_name, offset=None)

    # ------------------------------------------------------------------
    # EventContext builder
    # ------------------------------------------------------------------

    def _build_context(self,
                       footage_name: str | None,
                       offset: float | None) -> dict:
        now = time.time()
        return {
            "camera_id":              self.camera_id,
            "camera_label":           self.camera_label,
            "source_type":            self.source_type,
            "source":                 str(self.source),
            "wall_clock_time":        now,
            "wall_clock_readable":    datetime.fromtimestamp(now).strftime(
                                          "%Y-%m-%d %H:%M:%S"
                                      ),
            "footage_name":           footage_name,
            "footage_offset_seconds": offset,
            "frame_index":            self._frame_index
        }

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def is_done(self) -> bool:
        return self._done

    def get_frame_size(self) -> tuple[int, int]:
        """Returns (width, height). For image sources returns (0, 0) until first read."""
        if self._cap is not None:
            w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            return w, h
        return 0, 0

    def release(self) -> None:
        try:
            if self._cap and self._cap.isOpened():
                self._cap.release()
            log_event("INPUT_RELEASED", {"camera_id": self.camera_id})
        except Exception as e:
            log_error("INPUT_RELEASE_ERROR", e, {"camera_id": self.camera_id})