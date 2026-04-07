"""
Manages the face embedding database.

- Stores multiple embeddings per person (passport + augmented variants)
- Matching uses cosine similarity with configurable threshold
- Thread-safe reads and writes
- DB stored as JSON (embeddings as float lists)
"""

import os
import json
import numpy as np
from threading import Lock
from utils.logger import log_event, log_error, log_warn
from config.cooldown_config import FACE_MATCH_THRESHOLD


class IdentityManager:

    def __init__(self,
                 db_path: str = "data/identity_db.json",
                 threshold: float = FACE_MATCH_THRESHOLD):
        self.db_path = db_path
        self.threshold = threshold
        self._lock = Lock()
        self.db: dict[str, list[list[float]]] = self._load_db()

        log_event("IDENTITY_MANAGER_READY", {
            "db_path": db_path,
            "threshold": threshold,
            "total_persons": len(self.db)
        })

    # ------------------------------------------------------------------
    # DB persistence
    # ------------------------------------------------------------------

    def _load_db(self) -> dict:
        if not os.path.exists(self.db_path):
            log_warn("IDENTITY_DB_NOT_FOUND", {
                "db_path": self.db_path,
                "action": "starting_empty"
            })
            return {}

        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            log_event("IDENTITY_DB_LOADED", {
                "db_path": self.db_path,
                "persons": len(data)
            })
            return data
        except json.JSONDecodeError as e:
            log_error("IDENTITY_DB_JSON_ERROR", e, {"db_path": self.db_path})
            return {}
        except Exception as e:
            log_error("IDENTITY_DB_LOAD_ERROR", e, {"db_path": self.db_path})
            return {}

    def _save_db(self) -> None:
        """Persist the in-memory DB to disk. Must be called under self._lock."""
        try:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(self.db, f)
        except Exception as e:
            log_error("IDENTITY_DB_SAVE_ERROR", e)

    # ------------------------------------------------------------------
    # Enrollment
    # ------------------------------------------------------------------

    def add_embedding(self, person_id: str, embedding: np.ndarray) -> bool:
        """
        Add a single embedding for a person.
        Called by the enroll service (once per augmentation variant).
        Returns True on success.
        """
        try:
            emb_list = np.array(embedding, dtype=np.float32).tolist()

            with self._lock:
                self.db.setdefault(person_id, []).append(emb_list)
                self._save_db()

            log_event("EMBEDDING_ADDED", {
                "person_id": person_id,
                "total_embeddings": len(self.db[person_id])
            })
            return True

        except Exception as e:
            log_error("EMBEDDING_ADD_ERROR", e, {"person_id": person_id})
            return False

    def remove_person(self, person_id: str) -> bool:
        """Remove all embeddings for a person."""
        try:
            with self._lock:
                if person_id not in self.db:
                    log_warn("REMOVE_PERSON_NOT_FOUND", {"person_id": person_id})
                    return False
                del self.db[person_id]
                self._save_db()

            log_event("PERSON_REMOVED", {"person_id": person_id})
            return True

        except Exception as e:
            log_error("PERSON_REMOVE_ERROR", e, {"person_id": person_id})
            return False

    def list_persons(self) -> list[str]:
        with self._lock:
            return list(self.db.keys())

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------

    @staticmethod
    def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        """Cosine similarity between two vectors. Returns 0.0 on zero-norm."""
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    def match(self, embedding: np.ndarray) -> dict:
        """
        Match a live embedding against the database.

        Returns:
            {
                "status":    "MATCH" | "UNKNOWN" | "ERROR",
                "person_id": str | None,
                "score":     float
            }
        """
        if embedding is None:
            return {"status": "ERROR", "person_id": None, "score": 0.0}

        try:
            query = np.array(embedding, dtype=np.float32)
            best_person = None
            best_score = -1.0

            with self._lock:
                snapshot = {k: list(v) for k, v in self.db.items()}

            for person_id, embeddings in snapshot.items():
                for stored_emb in embeddings:
                    try:
                        score = self._cosine_similarity(
                            query, np.array(stored_emb, dtype=np.float32)
                        )
                        if score > best_score:
                            best_score = score
                            best_person = person_id
                    except Exception as e:
                        log_error("EMBEDDING_COMPARISON_ERROR", e, {
                            "person_id": person_id
                        })
                        continue

            if best_score >= self.threshold:
                return {
                    "status":    "MATCH",
                    "person_id": best_person,
                    "score":     round(best_score, 4)
                }

            return {
                "status":    "UNKNOWN",
                "person_id": None,
                "score":     round(best_score, 4)
            }

        except Exception as e:
            log_error("IDENTITY_MATCH_ERROR", e)
            return {"status": "ERROR", "person_id": None, "score": 0.0}