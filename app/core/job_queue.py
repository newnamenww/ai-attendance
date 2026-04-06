from queue import Queue as ThreadQueue
from app.core.config import settings

frame_queue = ThreadQueue(maxsize=settings.MAX_QUEUE_SIZE)