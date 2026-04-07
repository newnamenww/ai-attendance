import insightface
from insightface.app import FaceAnalysis
from app.core.config import settings

class FaceEngine:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(FaceEngine, cls).__new__(cls)
            # Suppress CUDA warnings by checking providers
            cls._instance.app = FaceAnalysis(name="buffalo_l", providers=['CUDAExecutionProvider', 'CPUExecutionProvider'])
            
            profile_cfg = settings.PROFILES[settings.ACTIVE_PROFILE]
            cls._instance.app.prepare(ctx_id=0, det_size=profile_cfg["dim"])
        return cls._instance

engine = FaceEngine()