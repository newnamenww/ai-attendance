"""
File-based kill switch.
Create a file named 'kill.switch' in the project root to stop all pipelines.
Delete it to allow restart.
"""

import os
from utils.logger import log_event

KILL_SWITCH_FILE = "kill.switch"


class KillSwitch:

    @staticmethod
    def should_stop() -> bool:
        """Return True if the kill switch file is present."""
        return os.path.exists(KILL_SWITCH_FILE)

    @staticmethod
    def arm() -> None:
        """Create the kill switch file programmatically."""
        try:
            with open(KILL_SWITCH_FILE, "w") as f:
                f.write("armed")
            log_event("KILL_SWITCH_ARMED", {"file": KILL_SWITCH_FILE})
        except Exception as e:
            from utils.logger import log_error
            log_error("KILL_SWITCH_ARM_ERROR", e)

    @staticmethod
    def disarm() -> None:
        """Remove the kill switch file."""
        try:
            if os.path.exists(KILL_SWITCH_FILE):
                os.remove(KILL_SWITCH_FILE)
                log_event("KILL_SWITCH_DISARMED")
        except Exception as e:
            from utils.logger import log_error
            log_error("KILL_SWITCH_DISARM_ERROR", e)