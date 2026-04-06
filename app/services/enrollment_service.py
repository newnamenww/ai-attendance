import numpy as np
from app.db.session import SessionLocal
from app.db.models import FaceEmbedding
from app.services.recognition_service import RecognitionService
from app.services.system_logger import SystemLogger


class EnrollmentService:

    def __init__(self):
        self.recog = RecognitionService()

    def enroll(self, user_id, frame):
        db = SessionLocal()

        try:
            faces = self.recog.detect_and_encode(frame)

            if not faces:
                SystemLogger.log("ERROR", "ENROLL_FAIL", "No face detected")
                return False

            # Take first face
            embedding = faces[0]

            # 🔥 IMPORTANT: Normalize BEFORE storing
            embedding = embedding / np.linalg.norm(embedding)

            record = FaceEmbedding(
                user_id=user_id,
                vector=embedding.tolist()
            )

            db.add(record)
            db.commit()

            SystemLogger.log("INFO", "ENROLL_SUCCESS", f"user={user_id}")

            return True

        finally:
            db.close()