"""
YOLO-based person detector.
Model path comes from system_config.json — not hardcoded.
Returns list of detection dicts in DeepSort-compatible format.
"""

from utils.logger import log_event, log_error, log_debug
from config.system_config import SystemConfig


class PersonDetector:

    def __init__(self, model_path: str | None = None):
        """
        model_path: override path; if None, reads from system_config.json.
        """
        try:
            from ultralytics import YOLO

            if model_path is None:
                cfg = SystemConfig()
                model_path = cfg.get("yolo_model_path", "models/yolo.pt")

            self.model = YOLO(model_path)
            log_event("DETECTOR_READY", {"model_path": model_path})

        except ImportError as e:
            log_error("YOLO_IMPORT_ERROR", e)
            raise
        except Exception as e:
            log_error("DETECTOR_INIT_ERROR", e, {"model_path": model_path})
            raise

    def detect(self, frame) -> list[dict]:
        """
        Run inference on a single frame.

        Returns list of:
            {
                "bbox":       [x1, y1, x2, y2],
                "confidence": float,
                "deepsort":   [x1, y1, w, h, conf]   ← ready for tracker
            }
        """
        if frame is None:
            log_debug("DETECTOR_NULL_FRAME")
            return []

        try:
            results = self.model(frame, verbose=False)[0]
            detections = []

            for box in results.boxes:
                cls = int(box.cls[0])
                if cls != 0:   # class 0 = person in COCO
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])
                conf = float(box.conf[0])

                w = x2 - x1
                h = y2 - y1

                if w <= 0 or h <= 0:
                    continue

                detections.append({
                    "bbox":      [x1, y1, x2, y2],
                    "confidence": conf,
                    "deepsort":  [x1, y1, w, h, conf]
                })

            log_debug("DETECTION_RESULT", {"count": len(detections)})
            return detections

        except Exception as e:
            log_error("DETECTION_ERROR", e)
            return []