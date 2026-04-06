from fastapi import FastAPI
from contextlib import asynccontextmanager
import threading
from app.services.embedding_loader import EmbeddingLoader
from app.services.recognition_service import RecognitionService
from app.workers.worker import worker
from app.api import control_api, footage_api, log_api
from app.api import enroll_api
#from app.db.init_db import init_pgvector

app.include_router(enroll_api.router, prefix="/enroll")


@asynccontextmanager
async def lifespan(app: FastAPI):
    recog = RecognitionService()
    embeddings = EmbeddingLoader.load()
    recog.load_embeddings(embeddings)

    threading.Thread(target=worker, daemon=True).start()

    yield


app = FastAPI(lifespan=lifespan)

app.include_router(control_api.router, prefix="/control")
app.include_router(footage_api.router, prefix="/footage")
app.include_router(log_api.router, prefix="/dev")