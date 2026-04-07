"""
config/system_config.py
------------------------
Loads system_config.json and exposes typed accessors.
Falls back to safe defaults if the file is missing or malformed.
"""

import json
import os
from utils.logger import log_event, log_error, log_warn


_DEFAULT_CONFIG = {
    "mode": "attendance",
    "performance": "low",
    "environment": "local",
    "logging": True,
    "resource_monitor": True,
    "cameras": [
        {
            "camera_id": "cam_01",
            "label": "Main Entrance",
            "source_type": "webcam",
            "source": 0,
            "enabled": True,
            "gateways": [
                {
                    "gateway_id": "gate_main",
                    "mode": "fullframe",
                    "entry_direction": "left_to_right"
                }
            ]
        }
    ],
    "identity_db_path": "data/identity_db.json",
    "log_dir": "logs",
    "hrms": {
        "enabled": False,
        "base_url": "",
        "api_key": "",
        "timeout_seconds": 10
    },
    "enroll": {
        "augment_passport_photos": True,
        "augmentation_variants": 4
    }
}


class SystemConfig:
    """
    Singleton-style config loader.
    Usage:
        cfg = SystemConfig()
        cameras = cfg.get("cameras")
    """

    def __init__(self, path: str = "config/system_config.json"):
        self.path = path
        self.config = self._load()

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def _load(self) -> dict:
        if not os.path.exists(self.path):
            log_warn("CONFIG_FILE_MISSING", {
                "path": self.path,
                "action": "using_defaults"
            })
            config = dict(_DEFAULT_CONFIG)
            self._save(config)
            return config

        try:
            with open(self.path, "r", encoding="utf-8") as f:
                user_config = json.load(f)

            # Deep-merge: user values override defaults
            config = dict(_DEFAULT_CONFIG)
            config.update(user_config)

            log_event("CONFIG_LOADED", {"path": self.path})
            return config

        except json.JSONDecodeError as e:
            log_error("CONFIG_JSON_PARSE_ERROR", e, {"path": self.path})
            return dict(_DEFAULT_CONFIG)

        except Exception as e:
            log_error("CONFIG_LOAD_ERROR", e, {"path": self.path})
            return dict(_DEFAULT_CONFIG)

    def _save(self, config: dict) -> None:
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4)
            log_event("CONFIG_DEFAULT_SAVED", {"path": self.path})
        except Exception as e:
            log_error("CONFIG_SAVE_ERROR", e)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    def get(self, key: str, default=None):
        return self.config.get(key, default)

    def get_cameras(self) -> list[dict]:
        return self.config.get("cameras", [])

    def get_enabled_cameras(self) -> list[dict]:
        return [c for c in self.get_cameras() if c.get("enabled", True)]

    def get_hrms_config(self) -> dict:
        return self.config.get("hrms", {})

    def get_enroll_config(self) -> dict:
        return self.config.get("enroll", {})

    def get_performance(self) -> str:
        return self.config.get("performance", "low")

    def get_mode(self) -> str:
        return self.config.get("mode", "attendance")