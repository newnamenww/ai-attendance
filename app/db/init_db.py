from sqlalchemy import text
from app.db.session import engine
from app.db.base import Base
from app.db.session import engine
from app.db import models
from app.db.models import SystemLog


def init_tables():
    Base.metadata.create_all(bind=engine)

def ensure_test_db():
    """
    Creates test DB if not exists (Postgres only)
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        # connect to default postgres DB to create ours
        from sqlalchemy import create_engine

        temp_engine = create_engine(
            "postgresql+psycopg2://postgres:postgress@localhost:5432/postgres"
        )

        with temp_engine.connect() as conn:
            conn.execute(text("COMMIT"))
            conn.execute(text("CREATE DATABASE attendance_test_db"))


def init_pgvector():
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS face_embedding_idx
        ON face_embeddings
        USING ivfflat (vector vector_cosine_ops)
        WITH (lists = 100);
        """))