from sqlalchemy import text
from app.db.session import engine


def init_pgvector():
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS face_embedding_idx
        ON face_embeddings
        USING ivfflat (vector vector_cosine_ops)
        WITH (lists = 100);
        """))