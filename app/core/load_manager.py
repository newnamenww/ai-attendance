import psutil
from app.core.config import settings

class LoadManager:

    @staticmethod
    def get_mode():
        if settings.MODE != "AUTO":
            return settings.MODE

        cpu = psutil.cpu_percent()
        memory = psutil.virtual_memory().percent

        if cpu < 50 and memory < 50:
            return "HIGH"
        elif cpu < 75:
            return "MID"
        return "LOW"