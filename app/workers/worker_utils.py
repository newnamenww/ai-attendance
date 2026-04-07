import time
from app.core.job_queue import frame_queue

def get_data_from_queue():
    """
    Safely retrieves a frame and its metadata from the global queue.
    Blocks slightly to prevent CPU pinning when the queue is empty.
    """
    if frame_queue.empty():
        time.sleep(0.01)
        return None
    
    try:
        # Expected dict format: {"frame": numpy_array, "camera_id": str, "ts": float}
        return frame_queue.get_nowait()
    except Exception:
        return None

def task_done():
    """Signals the queue that the processing of the item is complete."""
    frame_queue.task_done()