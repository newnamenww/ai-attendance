from fastapi import APIRouter
from app.core.state import GlobalState

router = APIRouter()

@router.post("/start")
def start():
    GlobalState.start()
    return {"status": "started"}

@router.post("/pause")
def pause():
    GlobalState.pause()
    return {"status": "paused"}

@router.post("/stop")
def stop():
    GlobalState.stop()
    return {"status": "stopped"}