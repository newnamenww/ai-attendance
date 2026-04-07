"""
DeepSort wrapper.
Instantiate ONCE per stream and call update() each frame.
Accepts detections in the "deepsort" format from detector.py.
"""

from utils.logger import log_event, log_error, log_debug


class DeepSortTracker:

    def __init__(self, max_age: int = 30):
        """
        max_age: frames a track is kept alive without a detection match.
        """
        try:
            from deep_sort_realtime.deepsort_tracker import DeepSort
            self.tracker = DeepSort(max_age=max_age)
            log_event("TRACKER_READY", {"max_age": max_age})
        except ImportError as e:
            log_error("DEEPSORT_IMPORT_ERROR", e)
            raise
        except Exception as e:
            log_error("TRACKER_INIT_ERROR", e)
            raise

    def update(self, detections: list[dict], frame) -> list[dict]:
        """
        detections: list of dicts from PersonDetector.detect()
                    Each must have a "deepsort" key → [x1, y1, w, h, conf]
        """
        if not detections:
            # Still call update with empty list so DeepSort can age out tracks
            try:
                self.tracker.update_tracks([], frame=frame)
            except Exception:
                pass
            return []

        try:
            # Extract deepsort-format list: [[x1,y1,w,h,conf], ...]
            ds_input = [d["deepsort"] for d in detections if "deepsort" in d]

            if not ds_input:
                return []

            raw_tracks = self.tracker.update_tracks(ds_input, frame=frame)

            results = []
            for track in raw_tracks:
                if not track.is_confirmed():
                    continue

                l, t, r, b = map(int, track.to_ltrb())
                results.append({
                    "track_id": track.track_id,
                    "bbox":     [l, t, r, b]
                })

            log_debug("TRACKER_UPDATE", {"active_tracks": len(results)})
            return results

        except Exception as e:
            log_error("TRACKING_ERROR", e)
            return []