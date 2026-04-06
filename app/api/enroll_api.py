from fastapi import APIRouter, UploadFile, File, Form
import cv2
import numpy as np

from app.services.enrollment_service import EnrollmentService

router = APIRouter()
service = EnrollmentService()


@router.post("/enroll")
async def enroll(user_id: int = Form(...), file: UploadFile = File(...)):

    contents = await file.read()
    np_arr = np.frombuffer(contents, np.uint8)
    frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

    success = service.enroll(user_id, frame)

    return {"success": success}