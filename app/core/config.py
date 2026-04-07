import os
from enum import Enum

class Profile(str, Enum):
    PERFORMANCE = "performance"
    BALANCED = "balanced"
    ACCURACY = "accuracy"

class Settings:
    PROJECT_NAME = "Attendance AI"
    ACTIVE_PROFILE = Profile.BALANCED 
    
    # Queue and Buffer Config
    MAX_QUEUE_SIZE = 100  # <--- THIS WAS MISSING
    
    # Database
    DATABASE_URL = "postgresql+psycopg2://postgres:postgress@localhost:5432/attendance_test_db"
    
    # Recognition Thresholds
    CONF_THRESHOLD = 0.75
    
    # Profile Definitions: (Detection Size, Frame Skip)
    PROFILES = {
        Profile.PERFORMANCE: {"dim": (320, 240), "skip": 5},
        Profile.BALANCED: {"dim": (640, 480), "skip": 2},
        Profile.ACCURACY: {"dim": (1280, 720), "skip": 0}
    }

settings = Settings()