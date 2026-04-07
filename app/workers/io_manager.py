import cv2
import time
import threading
from app.core.job_queue import frame_queue
from app.services.system_logger import SystemLogger

class StreamProducer(threading.Thread):
    def __init__(self, camera_id, source, input_type="webcam"):
        super().__init__(daemon=True)
        self.camera_id = camera_id
        self.source = source
        self.input_type = input_type
        self.running = True

    def run(self):
        print(f"DEBUG: Opening Source {self.source} using FFMPEG backend")
        
        # Explicitly forcing FFMPEG backend
        cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)
        
        if not cap.isOpened():
            print(f"❌ CRITICAL: Could not open {self.source}")
            SystemLogger.log("ERROR", "IO_OPEN_FAIL", str(self.source), self.camera_id)
            return

        while self.running:
            ret, frame = cap.read()
            if not ret:
                if self.input_type == "file":
                    print(f"🏁 End of file reached for {self.camera_id}")
                    break
                time.sleep(1) # Wait for stream recovery
                continue

            if not frame_queue.full():
                frame_queue.put({
                    "frame": frame,
                    "camera_id": self.camera_id,
                    "ts": time.time()
                })
            
            # Prevent thread from hogging CPU
            time.sleep(0.001)

        cap.release()