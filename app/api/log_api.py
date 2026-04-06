from fastapi import APIRouter
from app.db.session import SessionLocal
from app.db.models import RecognitionLog

router = APIRouter()

@router.get("/logs")
def get_logs(limit: int = 100):
    db = SessionLocal()
    try:
        logs = db.query(RecognitionLog).order_by(RecognitionLog.id.desc()).limit(limit).all()

        return [
            {
                "user_id": l.user_id,
                "confidence": l.confidence,
                "camera_id": l.camera_id,
                "camera_time": l.camera_time,
                "system_time": l.system_time
            }
            for l in logs
        ]
    finally:
        db.close()