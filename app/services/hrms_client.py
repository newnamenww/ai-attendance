import requests
from app.services.system_logger import SystemLogger


class HRMSClient:

    BASE_URL = "http://hrms/api"

    def send_attendance(self, data):
        try:
            requests.post(f"{self.BASE_URL}/attendance", json=data, timeout=2)
        except Exception as e:
            SystemLogger.log("ERROR", "HRMS_ATTENDANCE_FAIL", str(e))

    def request_footage(self, camera_id, time_range):
        try:
            requests.post(
                f"{self.BASE_URL}/footage",
                json={
                    "camera_id": camera_id,
                    "time_range": time_range
                },
                timeout=2
            )
        except Exception as e:
            SystemLogger.log("ERROR", "HRMS_FOOTAGE_FAIL", str(e))