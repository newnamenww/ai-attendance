import os

class Settings:
    # Mode from HRMS (HIGH, MID, LOW or AUTO)
    MODE = os.getenv("MODE", "AUTO")

    # Frame intervals (seconds)
    INTERVALS = {
        "HIGH": 0.5,
        "MID": 1.0,
        "LOW": 2.0
    }

    # Retry config
    RETRY = {
        "HIGH": 5,
        "MID": 3,
        "LOW": 0
    }

    # Hardware config
    USE_GPU = os.getenv("USE_GPU", "auto")

    # Queue config
    MAX_QUEUE_SIZE = 100

settings = Settings()