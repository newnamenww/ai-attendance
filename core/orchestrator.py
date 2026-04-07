import time

from config.system_config import SystemConfig
from utils.logger import log_event, log_resource_alert
from core.kill_switch import KillSwitch

try:
    import psutil
except ImportError:
    psutil = None


class Orchestrator:

    def __init__(self):
        self.config = SystemConfig().config

        self.mode = self.config.get("mode", "attendance")
        self.performance = self.config.get("performance", "low")
        self.camera_id = self.config.get("camera_id", 0)

        self.delay_map = {
            "high": 0.1,
            "mid": 0.3,
            "low": 1.0
        }

        self.delay = self.delay_map.get(self.performance, 1.0)

        self.pipeline = self._init_pipeline()

    def _init_pipeline(self):
        try:
            if self.mode == "attendance":
                from pipelines.attendance.service import AttendanceService
                return AttendanceService(camera_id=self.camera_id)

            elif self.mode == "surveillance":
                from pipelines.surveillance.service import SurveillanceService
                return SurveillanceService(camera_id=self.camera_id)

            else:
                raise ValueError("Invalid mode")

        except Exception as e:
            log_event("PIPELINE_INIT_ERROR", {"error": str(e)})
            raise

    def _monitor_resources(self):
        if not psutil:
            return

        try:
            cpu = psutil.cpu_percent()
            memory = psutil.virtual_memory().percent

            if memory > 80:
                log_resource_alert(cpu, memory, "HIGH_MEMORY", "Reduce load")

            elif cpu > 85:
                log_resource_alert(cpu, memory, "HIGH_CPU", "Reduce FPS")

        except Exception as e:
            log_event("RESOURCE_MONITOR_ERROR", {"error": str(e)})

    def run(self):
        log_event("SYSTEM_BOOT", {
            "mode": self.mode,
            "performance": self.performance
        })

        try:
            while True:

                if KillSwitch.should_stop():
                    log_event("KILL_SWITCH_TRIGGERED")
                    break

                result = self.pipeline.process()

                if result == "STOP":
                    break

                self._monitor_resources()

                time.sleep(self.delay)

        except KeyboardInterrupt:
            log_event("MANUAL_INTERRUPT")

        finally:
            self.pipeline.release()
            log_event("SYSTEM_SHUTDOWN")