import numpy as np
import insightface
from insightface.app import FaceAnalysis
from app.services.system_logger import SystemLogger


class RecognitionService:

    def __init__(self):
        self.app = FaceAnalysis(name="buffalo_l")
        SystemLogger.log("INFO", "MODEL_INIT", f"InsightFace loaded")

        # Auto GPU/CPU
        try:
            self.app.prepare(ctx_id=0)  # GPU
        except:
            self.app.prepare(ctx_id=-1)  # CPU fallback

        # cache embeddings (loaded later from DB)
        self.db_embeddings = {}

    def load_embeddings(self, db_embeddings):
        """
        db_embeddings = {user_id: np.array([...])}
        """
        self.db_embeddings = db_embeddings

    def detect_and_encode(self, frame):
        faces = self.app.get(frame)

        results = []
        for face in faces:
            embedding = face.embedding
            norm_embedding = embedding / np.linalg.norm(embedding)
            results.append(norm_embedding)

        return results

    def match(self, embedding, db_embeddings=None):
        if db_embeddings is None:
            db_embeddings = self.db_embeddings

        best_match = None
        best_score = -1

        for user_id, db_emb in db_embeddings.items():
            score = np.dot(embedding, db_emb)  # cosine similarity

            if score > best_score:
                best_score = score
                best_match = user_id

        return best_match, float(best_score)