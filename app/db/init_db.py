from sqlalchemy import text
from app.db.session import engine
from app.db.base import Base
# Import models to ensure they are registered with Base
from app.db import models 

def init_db():
    """
    1. Activates pgvector extension
    2. Creates all tables
    """
    try:
        with engine.connect() as conn:
            # This is the critical missing step
            print("🔧 Enabling pgvector extension...")
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
            conn.commit()
            
            print("🏗️ Creating database tables...")
            Base.metadata.create_all(bind=engine)
            print("✅ Database initialized successfully.")
    except Exception as e:
        print(f"❌ Database init failed: {e}")

if __name__ == "__main__":
    init_db()