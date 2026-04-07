import cv2
import time

from utils.logger import log_event
from core.kill_switch import KillSwitch

from ai.detector import PersonDetector
from ai.tracker import DeepSortTracker
from ai.face import FaceExtractor

from core.identity_manager import IdentityManager
from core.event_manager import EventManager
from core.timeline_engine import TimelineEngine


class SurveillanceService:

    def __init__(self, camera_id=0):
        self.cap = cv2.VideoCapture(camera_id)

        if not self.cap.isOpened():
            log_event("CAMERA_ERROR", {"camera_id": camera_id})
            raise RuntimeError("Camera not accessible")

        self.detector = PersonDetector()
        self.tracker = DeepSortTracker()
        self.face = FaceExtractor()

        self.identity = IdentityManager()
        self.events = EventManager()
        self.timeline = TimelineEngine()

        self.active_tracks = {}

    def process(self):

        if KillSwitch.should_stop():
            return "STOP"

        ret, frame = self.cap.read()

        if not ret or frame is None:
            log_event("FRAME_FAIL")
            return None

        detections = self.detector.detect(frame)
        tracks = self.tracker.update(detections, frame)

        current_ids = set()

        for track in tracks:
            track_id = track.track_id
            bbox = track.to_ltrb()

            current_ids.add(track_id)

            x1, y1, x2, y2 = map(int, bbox)

            face_img = self.face.extract(frame, (x1, y1, x2, y2))

            if face_img is None:
                continue

            emb = self.face.get_embedding(face_img)

            if emb is None:
                continue

            match = self.identity.match(emb)

            if track_id not in self.active_tracks:

                if match["status"] == "MATCH":
                    event = self.events.entry(track_id, match, camera_id=0)
                else:
                    event = self.events.unknown(track_id, camera_id=0)

                self.timeline.record_event(event)
                self.active_tracks[track_id] = match

            else:
                # late recognition
                if (
                    self.active_tracks[track_id].get("status") == "UNKNOWN"
                    and match["status"] == "MATCH"
                ):
                    event = self.events.update_identity(track_id, match, camera_id=0)
                    self.timeline.reconcile_update(track_id, match)
                    self.active_tracks[track_id] = match

        # exit detection
        exited = set(self.active_tracks.keys()) - current_ids

        for track_id in exited:
            event = self.events.exit(track_id)
            if event:
                self.timeline.record_event(event)
            del self.active_tracks[track_id]

        return True

    def release(self):
        if self.cap.isOpened():
            self.cap.release()
        cv2.destroyAllWindows()