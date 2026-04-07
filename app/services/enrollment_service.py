import numpy as np
import cv2
from app.db.session import SessionLocal
from app.db.models import User, FaceEmbedding
from app.core.engine import engine
from app.services.system_logger import SystemLogger

class EnrollmentService:
    def enroll_user(self, name, employee_id, image_path):
        """
        Loads an image from disk, extracts the embedding, and saves to PG.
        """
        # 1. Load Image
        frame = cv2.imread(image_path)
        if frame is None:
            return False, "Could not read image file"

        # 2. Extract Embedding using the Singleton Engine
        faces = engine.app.get(frame)
        if not faces:
            return False, "No face detected in the provided photo"

        # Take the largest face (the primary subject)
        face = max(faces, key=lambda x: (x.bbox[2] - x.bbox[0]) * (x.bbox[3] - x.bbox[1]))
        embedding = face.embedding
        
        # 3. Normalize for Cosine Similarity
        norm_embedding = embedding / np.linalg.norm(embedding)

        db = SessionLocal()
        try:
            # 4. Create User Record
            user = User(name=name, employee_id=employee_id)
            db.add(user)
            db.flush() # Get the auto-generated ID

            # 5. Store Vector
            vector_record = FaceEmbedding(
                user_id=user.id,
                vector=norm_embedding.tolist()
            )
            db.add(vector_record)
            db.commit()
            
            SystemLogger.log("INFO", "ENROLL_SUCCESS", f"User {name} ({employee_id}) enrolled")
            return True, "Success"
        except Exception as e:
            db.rollback()
            return False, str(e)
        finally:
            db.close()