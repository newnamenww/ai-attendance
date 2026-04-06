import cv2
import time
from app.core.state import GlobalState
from app.core.config import settings
from app.core.load_manager import LoadManager
from app.core.job_queue import frame_queue

class VideoService:

    def __init__(self, source):
        self.cap = cv2.VideoCapture(source)

    def stream(self):
        while True:
            if not GlobalState.is_running():
                time.sleep(1)
                continue

            mode = LoadManager.get_mode()
            interval = settings.INTERVALS[mode]

            ret, frame = self.cap.read()
            if not ret:
                continue

            if not frame_queue.full():
                frame_queue.put((frame, time.time(), self.source))

            time.sleep(interval)