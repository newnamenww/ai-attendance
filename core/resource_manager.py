"""
core/resource_manager.py
-------------------------
Monitors system RAM and CPU.
Decides performance mode and max concurrent streams.
"""

from utils.logger import log_event, log_error, log_resource_alert
from config.cooldown_config import (
    RAM_HIGH_THRESHOLD_PCT,
    RAM_CRITICAL_THRESHOLD_PCT,
    CPU_HIGH_THRESHOLD_PCT,
    RAM_STREAMS_MAP,
)

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    psutil = None
    _PSUTIL_AVAILABLE = False


class ResourceManager:

    def __init__(self):
        if not _PSUTIL_AVAILABLE:
            log_event("RESOURCE_MANAGER_PSUTIL_MISSING", {
                "note": "Install psutil for resource monitoring. Defaulting to low performance."
            })
        log_event("RESOURCE_MANAGER_INIT", {"psutil": _PSUTIL_AVAILABLE})

    def get_stats(self) -> dict:
        if not _PSUTIL_AVAILABLE:
            return {"cpu_pct": 0.0, "memory_pct": 0.0, "available_gb": 4.0}
        try:
            cpu = psutil.cpu_percent(interval=0.1)
            mem = psutil.virtual_memory()
            return {
                "cpu_pct":      cpu,
                "memory_pct":   mem.percent,
                "available_gb": round(mem.available / (1024 ** 3), 2)
            }
        except Exception as e:
            log_error("RESOURCE_STATS_ERROR", e)
            return {"cpu_pct": 0.0, "memory_pct": 0.0, "available_gb": 4.0}

    def get_performance_mode(self) -> str:
        """Returns 'high' | 'mid' | 'low' based on current resources."""
        stats = self.get_stats()
        if stats["memory_pct"] > RAM_CRITICAL_THRESHOLD_PCT:
            log_resource_alert(stats["cpu_pct"], stats["memory_pct"],
                               "CRITICAL_MEMORY", "Forcing LOW mode")
            return "low"
        if stats["memory_pct"] > RAM_HIGH_THRESHOLD_PCT or \
                stats["cpu_pct"] > CPU_HIGH_THRESHOLD_PCT:
            return "mid"
        return "high"

    def get_max_streams(self) -> int:
        """Returns max safe concurrent streams based on available RAM."""
        stats = self.get_stats()
        avail = stats["available_gb"]
        # RAM_STREAMS_MAP: {min_gb: max_streams} — pick highest matching
        for min_gb in sorted(RAM_STREAMS_MAP.keys(), reverse=True):
            if avail >= min_gb:
                return RAM_STREAMS_MAP[min_gb]
        return 1

    def check_and_alert(self) -> None:
        """Call periodically. Logs alerts if thresholds exceeded."""
        if not _PSUTIL_AVAILABLE:
            return
        stats = self.get_stats()
        if stats["memory_pct"] > RAM_HIGH_THRESHOLD_PCT:
            log_resource_alert(stats["cpu_pct"], stats["memory_pct"],
                               "HIGH_MEMORY", "Reduce active streams")
        elif stats["cpu_pct"] > CPU_HIGH_THRESHOLD_PCT:
            log_resource_alert(stats["cpu_pct"], stats["memory_pct"],
                               "HIGH_CPU", "Reduce FPS / processing rate")