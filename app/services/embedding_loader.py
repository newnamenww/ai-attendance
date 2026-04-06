import numpy as np
from app.db.session import SessionLocal
from app.db.models import FaceEmbedding


class EmbeddingLoader:

    @staticmethod
    def load():
        db = SessionLocal()
        try:
            records = db.query(FaceEmbedding).all()

            embeddings = {}
            for r in records:
                embeddings[r.user_id] = np.array(r.vector)

            return embeddings

        finally:
            db.close()