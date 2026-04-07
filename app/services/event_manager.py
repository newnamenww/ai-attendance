import time
import datetime
from datetime import timezone
from app.db.session import SessionLocal
from app.db.models import RecognitionLog, Attendance, SystemLog
from app.core.config import settings
from app.services.system_logger import SystemLogger

class EventManager:
    def __init__(self):
        pass

    def process_recognition(self, user_id, confidence, camera_id, camera_ts):
        """
        Processes a face match. 
        Logs entry to DB and determines if a visitor alert or attendance log is needed.
        """
        db = SessionLocal()
        try:
            # logs with camera id, timestamp, and processing timestamp
            new_log = RecognitionLog(
                user_id=user_id if user_id else None,
                confidence=confidence,
                camera_id=camera_id,
                camera_time=camera_ts,
                system_time=datetime.datetime.now(timezone.utc)
            )
            db.add(new_log)
            db.commit()

            if user_id and confidence >= settings.CONF_THRESHOLD:
                self._mark_attendance(db, user_id, camera_id)
            else:
                # Visitor Tag logic
                SystemLogger.log("WARNING", "VISITOR_DETECTED", f"Unknown face at {camera_id}")
        finally:
            db.close()

    def _mark_attendance(self, db, user_id, camera_id):
        # Logic to fill attendance table
        pass

    def run_recovery_check(self):
        """
        Checks logs to see if system shutdown was graceful.
        If not, identifies time gaps for potential footage review.
        """
        db = SessionLocal()
        last_log = db.query(SystemLog).order_by(SystemLog.id.desc()).first()
        if last_log and last_log.event != "GRACEFUL_STOP":
            SystemLogger.log("CRITICAL", "RECOVERY_NEEDED", f"System gaps detected since {last_log.created_at}")
        db.close()