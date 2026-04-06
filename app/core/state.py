from enum import Enum

class SystemState(str, Enum):
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"

class GlobalState:
    state = SystemState.RUNNING
    current_mode = "MID"

    @classmethod
    def is_running(cls):
        return cls.state == SystemState.RUNNING

    @classmethod
    def pause(cls):
        cls.state = SystemState.PAUSED

    @classmethod
    def stop(cls):
        cls.state = SystemState.STOPPED

    @classmethod
    def start(cls):
        cls.state = SystemState.RUNNING