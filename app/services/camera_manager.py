import threading
from app.services.video_service import VideoService

class CameraManager:

    def __init__(self):
        self.cameras = {}

    def add_camera(self, camera_id, source):
        if camera_id in self.cameras:
            return

        service = VideoService(source)
        thread = threading.Thread(target=service.stream, daemon=True)

        self.cameras[camera_id] = thread
        thread.start()

    def remove_camera(self, camera_id):
        if camera_id in self.cameras:
            # soft removal (stream loop handles state)
            del self.cameras[camera_id]