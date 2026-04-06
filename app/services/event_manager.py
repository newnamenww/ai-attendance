import datetime
from datetime import timezone

from app.db.session import SessionLocal
from app.db.models import Attendance
from app.services.logger_service import LoggerService
from app.services.retry_service import RetryService
from app.services.hrms_client import HRMSClient
from app.services.system_logger import SystemLogger
from app.core.config import settings

CONF_THRESHOLD = 0.75


class EventManager:

    def __init__(self):
        self.retry_service = RetryService()

    def process_event(self, user_id, confidence, camera_id, camera_time, mode):

        LoggerService.log(user_id, confidence, camera_id, camera_time)

        SystemLogger.log(
            "INFO",
            "FACE_DETECTED",
            f"user={user_id}, confidence={confidence}",
            camera_id
        )

        if not user_id or confidence < CONF_THRESHOLD:
            SystemLogger.log(
                "WARNING",
                "UNKNOWN_FACE",
                f"confidence={confidence}",
                camera_id
            )
            self.handle_unknown(camera_id, camera_time, mode)
            return

        db = SessionLocal()

        try:
            today = datetime.date.today()

            record = db.query(Attendance).filter(
                Attendance.user_id == user_id,
                Attendance.check_in >= datetime.datetime.combine(today, datetime.time.min)
            ).first()

            now = datetime.datetime.now(timezone.utc)

            if not record:
                record = Attendance(user_id=user_id, check_in=now)
                db.add(record)

                SystemLogger.log("INFO", "CHECK_IN", f"user={user_id}", camera_id)

            else:
                if record.check_out is None:
                    record.check_out = now

                    SystemLogger.log("INFO", "CHECK_OUT", f"user={user_id}", camera_id)

            db.commit()

            HRMSClient().send_attendance({
                "user_id": user_id,
                "timestamp": now.isoformat()
            })

        finally:
            db.close()

    def handle_unknown(self, camera_id, camera_time, mode):
        retries = settings.RETRY[mode]
        key = f"{camera_id}_{camera_time}"

        SystemLogger.log("INFO", "RETRY_ATTEMPT", key, camera_id)

        if self.retry_service.should_retry(key, retries):
            return

        SystemLogger.log("ERROR", "RETRY_FAILED", key, camera_id)
        self.notify_hrms(camera_id, camera_time)

    def notify_hrms(self, camera_id, camera_time):
        HRMSClient().request_footage(
            camera_id=camera_id,
            time_range={
                "from": camera_time - 10,
                "to": camera_time + 10
            }
        )