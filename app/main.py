from fastapi import FastAPI
import threading

#from app.db.init_db import init_db
from app.api import enroll_api
from app.workers.worker import worker
from app.workers.camera_producer import start_camera

app = FastAPI()

print("🚀 Starting application...")

# ✅ init DB
#init_db()

# ✅ register routes
app.include_router(enroll_api.router, prefix="/enroll")

# ✅ start worker
print("🧠 Starting worker thread")
threading.Thread(target=worker, daemon=True).start()

# ✅ start camera producer
print("📸 Starting camera producer thread")
thread = threading.Thread(
    target=start_camera,
    args=(r'app\test\test.mp4', "CAM_1"),
    daemon=True
)
thread.start()