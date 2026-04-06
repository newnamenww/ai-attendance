import cv2
import time
from datetime import datetime,timezone
from app.core.job_queue import frame_queue
from app.services.system_logger import SystemLogger



def start_camera(source=0, camera_id="CAM_1"):
    print("start")
    cap = cv2.VideoCapture(r'C:\Users\Vijay\atendance\app\test\test.mp4', cv2.CAP_FFMPEG)
    print('cap')

    if not cap.isOpened():
        print("❌ Camera/Video not accessible")
        SystemLogger.log("ERROR", "Camera_error", 'no cam', camera_id)
        return

    # low config optimization
    print('cam open')
    cap.set(3, 320)
    cap.set(4, 240)
    time.sleep(1)

    while True:
        SystemLogger.log("SUCCESS", "Camera_accessed", 'camera', camera_id)
        ret, frame = cap.read()

        if not ret:
            # loop video file
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            if isinstance(source, str):
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            else:
                print("❌ Frame read failed")
                break

        ts = datetime.now(timezone.utc)

        # push frame to queue
        frame_queue.put((frame, ts, camera_id))

        time.sleep(1)  # low config mode