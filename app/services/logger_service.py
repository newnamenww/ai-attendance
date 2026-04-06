from datetime import datetime, timezone
from app.db.session import SessionLocal
from app.db.models import RecognitionLog
from app.services.system_logger import SystemLogger


class LoggerService:

    @staticmethod
    def log(user_id, confidence, camera_id, camera_time):
        db = SessionLocal()
        try:
            log = RecognitionLog(
                user_id=user_id,
                confidence=confidence,
                camera_id=camera_id,
                camera_time=camera_time,
                system_time=datetime.now(timezone.utc)
            )
            db.add(log)
            db.commit()

            SystemLogger.log(
                "INFO",
                "RECOGNITION_LOGGED",
                f"user={user_id}, confidence={confidence}",
                camera_id
            )

        finally:
            db.close()