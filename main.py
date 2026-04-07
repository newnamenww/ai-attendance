from core.orchestrator import Orchestrator
from utils.logger import log_event


def bootstrap():
    """
    Initializes and starts the system
    """
    try:
        log_event("BOOTSTRAP_INIT")

        orchestrator = Orchestrator()
        orchestrator.run()

    except Exception as e:
        log_event("FATAL_ERROR", {"error": str(e)})


if __name__ == "__main__":
    bootstrap()