import time
from app.core.job_queue import frame_queue
from app.services.recognition_service import RecognitionService
from app.services.event_manager import EventManager
from app.core.load_manager import LoadManager
from app.services.system_logger import SystemLogger

recog = RecognitionService()
manager = EventManager()


def worker():
    while True:
        if frame_queue.empty():
            time.sleep(0.1)
            continue

        frame, ts, camera_id = frame_queue.get()

        try:
            faces = recog.detect_and_encode(frame)
            mode = LoadManager.get_mode()

            for face in faces:
                user_id, score = recog.match(face)
                manager.process_event(user_id, score, camera_id, ts, mode)

        except Exception as e:
            SystemLogger.log("ERROR", "WORKER_ERROR", str(e), camera_id)