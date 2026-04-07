import uvicorn
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.workers.io_manager import StreamProducer
from app.workers.worker import recognition_worker
from app.services.system_logger import SystemLogger
from app.core.config import settings
from app.db.init_db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"🚀 {settings.PROJECT_NAME} Lifespan Starting...")
    
    # 1. Initialize Database and Extensions
    init_db()
    
    # 2. Recovery checks & Workers
    # event_manager.run_recovery_check() 
    threading.Thread(target=recognition_worker, daemon=True).start()
    
    # 2. Start the Producers
    # Forcing FFMPEG via source string or API preference
    sources = [
        {"id": "TEST_FILE", "src": r'app/test/test.mp4', "type": "file"}
    ]
    
    for s in sources:
        producer = StreamProducer(s["id"], s["src"], s["type"])
        producer.start()
        print(f"📸 Producer started for {s['id']}")

    yield
    print("🛑 Lifespan Shutting Down...")

app = FastAPI(lifespan=lifespan)

# Health check route to verify API is live
@app.get("/health")
def health():
    return {"status": "online"}

if __name__ == "__main__":
    # This triggers the lifespan and starts the producers/workers
    uvicorn.run(app, host="0.0.0.0", port=8000)
    
