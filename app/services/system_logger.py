from app.db.session import SessionLocal
from app.db.models import SystemLog
from datetime import datetime, timezone


class SystemLogger:

    @staticmethod
    def log(level, event, message, camera_id=None):
        db = SessionLocal()
        try:
            log = SystemLog(
                level=level,
                event=event,
                message=message,
                camera_id=camera_id,
                created_at=datetime.now(timezone.utc)
            )
            db.add(log)
            db.commit()
        finally:
            db.close()