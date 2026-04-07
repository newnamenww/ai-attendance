import time
from app.workers.worker_utils import get_data_from_queue, task_done
from app.core.engine import engine
from app.services.recognition_service import RecognitionService
from app.services.event_manager import EventManager
from app.services.system_logger import SystemLogger

# Initialize services outside the loop for efficiency
recog_service = RecognitionService()
event_manager = EventManager()


def recognition_worker():
    """
    The main consumer loop that performs AI inference and database matching.
    """
    print("🧠 Recognition Worker Started...")
    
    while True:
        data = get_data_from_queue()
        
        if data is None:
            continue

        frame = data.get("frame")
        camera_id = data.get("camera_id")
        capture_ts = data.get("ts")

        try:
            # 1. Detection & Feature Extraction (AI Engine)
            # engine.app is our Singleton FaceAnalysis instance
            faces = engine.app.get(frame)

            if not faces:
                # Still notify event manager so it can log an "Empty/No Face" 
                # or handle visitor logic if that's your preference.
                # Currently, we just skip to save DB resources.
                continue

            for face in faces:
                # 2. Vector Matching (Phase 3: Database Search)
                # This uses the pgvector service we defined previously
                user_id, confidence = recog_service.find_match(face.embedding)

                # 3. Handle Business Logic (Phase 3: Logs/Attendance)
                # If user_id is None, event_manager tags this as a 'Visitor'
                event_manager.process_recognition(
                    user_id=user_id,
                    confidence=float(confidence),
                    camera_id=camera_id,
                    camera_ts=capture_ts
                )

        except Exception as e:
            SystemLogger.log("ERROR", "WORKER_EXECUTION_FAIL", str(e), camera_id)
            print(f"❌ Worker Error: {e}")
        
        finally:
            task_done()