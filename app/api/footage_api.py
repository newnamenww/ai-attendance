from fastapi import APIRouter, UploadFile, File
import cv2
import numpy as np
from app.services.event_manager import EventManager
from app.services.recognition_service import RecognitionService
from app.core.load_manager import LoadManager

router = APIRouter()

recog = RecognitionService()
manager = EventManager()


@router.post("/upload-footage")
async def upload_footage(file: UploadFile = File(...), camera_id: str = "unknown"):
    
    contents = await file.read()
    np_arr = np.frombuffer(contents, np.uint8)
    video = cv2.VideoCapture(cv2.imdecode(np_arr, cv2.IMREAD_COLOR))

    results = []
    mode = LoadManager.get_mode()

    while True:
        ret, frame = video.read()
        if not ret:
            break

        ts = video.get(cv2.CAP_PROP_POS_MSEC) / 1000

        faces = recog.detect_and_encode(frame)

        for face in faces:
            user_id, score = recog.match(face, {})
            manager.process_event(user_id, score, camera_id, ts, mode)
            results.append((user_id, score))

    return {"processed": len(results)}