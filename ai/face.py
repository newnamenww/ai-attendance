"""
Face extraction and embedding using InsightFace (ArcFace backbone).
Instantiate ONCE per stream. Do NOT re-instantiate per frame.

Embedding: 512-dimensional float32 vector.
Similarity metric: cosine similarity (see identity_manager.py).
"""

import cv2
import numpy as np
from utils.logger import log_event, log_error, log_debug

try:
    from insightface.app import FaceAnalysis
    _INSIGHTFACE_AVAILABLE = True
except ImportError:
    FaceAnalysis = None
    _INSIGHTFACE_AVAILABLE = False


class FaceExtractor:

    def __init__(self, det_size: tuple[int, int] = (640, 640)):
        if not _INSIGHTFACE_AVAILABLE:
            raise RuntimeError(
                "InsightFace is not installed. "
                "Run: pip install insightface onnxruntime"
            )
        try:
            self.app = FaceAnalysis(providers=["CPUExecutionProvider"])
            self.app.prepare(ctx_id=-1, det_size=det_size)
            log_event("FACE_EXTRACTOR_READY", {"det_size": det_size})
        except Exception as e:
            log_error("FACE_EXTRACTOR_INIT_ERROR", e)
            raise

    # ------------------------------------------------------------------
    # Crop extraction
    # ------------------------------------------------------------------

    def extract_crop(self, frame: np.ndarray,
                     bbox: list[int] | tuple) -> np.ndarray | None:
        """
        Safely crop the face/person region from a frame.
        Clamps coordinates to frame bounds.
        Returns None if the crop is empty.
        """
        try:
            x1, y1, x2, y2 = bbox
            h, w = frame.shape[:2]
            x1 = max(0, int(x1))
            y1 = max(0, int(y1))
            x2 = min(w, int(x2))
            y2 = min(h, int(y2))

            if x2 <= x1 or y2 <= y1:
                log_debug("FACE_EMPTY_CROP", {"bbox": list(bbox)})
                return None

            crop = frame[y1:y2, x1:x2]
            if crop.size == 0:
                return None
            return crop

        except Exception as e:
            log_error("FACE_CROP_ERROR", e, {"bbox": list(bbox)})
            return None

    # ------------------------------------------------------------------
    # Enhancement
    # ------------------------------------------------------------------

    @staticmethod
    def _enhance(img: np.ndarray) -> np.ndarray:
        """Mild brightness/contrast boost for low-quality CCTV frames."""
        try:
            return cv2.convertScaleAbs(img, alpha=1.2, beta=10)
        except Exception:
            return img

    # ------------------------------------------------------------------
    # Embedding
    # ------------------------------------------------------------------

    def get_embedding(self, face_img: np.ndarray | None) -> np.ndarray | None:
        """
        Extract ArcFace embedding from a face/person crop.

        Steps:
          1. Enhance image
          2. Run InsightFace detector+embedder on the crop
          3. Return embedding of the highest-confidence detected face

        Returns None if no face is found in the crop.
        """
        if face_img is None or face_img.size == 0:
            return None

        try:
            enhanced = self._enhance(face_img)
            faces = self.app.get(enhanced)

            if not faces:
                log_debug("FACE_NOT_DETECTED_IN_CROP",
                          {"crop_shape": face_img.shape})
                return None

            # If multiple faces detected in crop, take the one with
            # the highest detection score
            best = max(faces, key=lambda f: float(f.det_score))

            if best.embedding is None:
                return None

            return np.array(best.embedding, dtype=np.float32)

        except Exception as e:
            log_error("FACE_EMBEDDING_ERROR", e)
            return None