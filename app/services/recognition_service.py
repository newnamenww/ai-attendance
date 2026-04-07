import numpy as np
from sqlalchemy import text
from app.db.session import SessionLocal
from app.core.config import settings

class RecognitionService:
    def find_match(self, face_embedding):
        """
        Uses pgvector <=> operator to find the most similar face in the DB.
        """
        # Normalize the incoming face embedding
        norm_emb = face_embedding / np.linalg.norm(face_embedding)
        
        db = SessionLocal()
        try:
            # pgvector Cosine Distance: 1 - (A · B) / (||A|| ||B||)
            # We convert distance to confidence: 1 - distance
            query = text("""
                SELECT user_id, 1 - (vector <=> :val) AS confidence
                FROM face_embeddings
                ORDER BY vector <=> :val
                LIMIT 1
            """)
            
            result = db.execute(query, {"val": str(norm_emb.tolist())}).fetchone()
            
            if result and result.confidence >= settings.CONF_THRESHOLD:
                return int(result.user_id), float(result.confidence)
            
            return None, (float(result.confidence) if result else 0.0)
        finally:
            db.close()