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

    # DATABASE CONFIG

    # 🔴 Production (HRMS will provide this later)
    # DATABASE_URL = "postgresql+psycopg2://<hrms_user>:<password>@<hrms_host>:5432/<hrms_db>"

    # 🟢 Local testing DB (ACTIVE NOW)
    DATABASE_URL = "postgresql+psycopg2://postgres:postgress@localhost:5432/attendance_test_db"

    # Optional fallback (if Postgres not available)
    # DATABASE_URL = "sqlite:///./test.db"

settings = Settings()