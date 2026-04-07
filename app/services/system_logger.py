from app.db.session import SessionLocal
from datetime import datetime, timezone

class SystemLogger:
    @staticmethod
    def log(level, event, message, camera_id=None):
        # Move import here to prevent circular dependency
        from app.db.models import SystemLog 
        
        db = SessionLocal()
        try:
            new_log = SystemLog(
                level=level,
                event=event,
                message=message,
                camera_id=camera_id,
                created_at=datetime.now(timezone.utc)
            )
            db.add(new_log)
            db.commit()
        except Exception as e:
            print(f"Logging failed: {e}")
        finally:
            db.close()