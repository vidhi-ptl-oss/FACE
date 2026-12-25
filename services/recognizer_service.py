"""Real-time LBPH face recognizer service with confidence scoring and HUD rendering."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from config.settings import DEFAULT_LBPH_THRESHOLD, LABEL_MAP_PATH, MODEL_PATH
from services.face_detector import FaceDetector
from services.model_trainer import ensure_lbph_available
from utils.logger import get_logger

logger = get_logger("services.recognizer")


@dataclass(frozen=True)
class RecognitionResult:
    bbox: tuple[int, int, int, int]
    is_known: bool
    user_id: str | None
    full_name: str
    department: str
    distance: float
    confidence_pct: float


class FaceRecognizerService:
    def __init__(self, model_path: Path | str | None = None, label_map_path: Path | str | None = None, threshold: float = DEFAULT_LBPH_THRESHOLD) -> None:
        self.model_path = Path(model_path) if model_path else MODEL_PATH
        self.label_map_path = Path(label_map_path) if label_map_path else LABEL_MAP_PATH
        self.threshold = float(threshold)
        self.detector = FaceDetector()
        self._recognizer = None
        self._label_map: dict[int, dict[str, str]] = {}
        self._lock = threading.RLock()

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._recognizer is not None and len(self._label_map) > 0

    def load_model(self) -> tuple[bool, str]:
        with self._lock:
            try:
                ensure_lbph_available()
            except RuntimeError as exc:
                return False, str(exc)
            if not self.model_path.exists():
                return False, "Trained model not found. Capture face samples and run Model Training first."
            if not self.label_map_path.exists():
                return False, "Label map missing. Please retrain the model."
            try:
                recognizer = cv2.face.LBPHFaceRecognizer_create()
                recognizer.read(str(self.model_path))
                raw_map = json.loads(self.label_map_path.read_text(encoding="utf-8"))
                parsed_map = {int(k): v for k, v in raw_map.items()}
                if not parsed_map:
                    return False, "Label map is empty. Retrain the model."
                self._recognizer = recognizer
                self._label_map = parsed_map
                return True, f"Model loaded ({len(parsed_map)} employee(s))."
            except Exception as exc:
                self._recognizer = None
                self._label_map = {}
                return False, f"Failed to load model: {exc}"

    @staticmethod
    def distance_to_confidence(distance: float, max_distance: float = 120.0) -> float:
        clamped = max(0.0, min(distance, max_distance))
        return round((1.0 - clamped / max_distance) * 100.0, 1)

    def recognize_frame(self, frame_bgr: np.ndarray) -> list[RecognitionResult]:
        with self._lock:
            if self._recognizer is None:
                return []
            boxes, gray = self.detector.detect_faces(frame_bgr)
            results: list[RecognitionResult] = []
            for bbox in boxes:
                roi = self.detector.extract_face_roi(gray, bbox)
                label_id, distance = self._recognizer.predict(roi)
                distance = float(distance)
                conf = self.distance_to_confidence(distance)
                if label_id in self._label_map and distance <= self.threshold:
                    info = self._label_map[label_id]
                    results.append(RecognitionResult(bbox, True, info.get("user_id"), info.get("full_name", "Unknown"), info.get("department", ""), round(distance, 2), conf))
                else:
                    results.append(RecognitionResult(bbox, False, None, "Unknown Person", "", round(distance, 2), conf))
            return results

    @staticmethod
    def draw_annotation(frame_bgr: np.ndarray, result: RecognitionResult, badge_text: str | None = None, status_color_bgr: tuple[int, int, int] | None = None) -> None:
        x, y, w, h = result.bbox
        color = status_color_bgr if status_color_bgr is not None else ((16, 185, 129) if result.is_known else (68, 68, 239))
        cv2.rectangle(frame_bgr, (x, y), (x + w, y + h), color, 2)
        corner = max(14, min(28, w // 5))
        t = 4
        cv2.line(frame_bgr, (x, y), (x + corner, y), color, t); cv2.line(frame_bgr, (x, y), (x, y + corner), color, t)
        cv2.line(frame_bgr, (x + w, y), (x + w - corner, y), color, t); cv2.line(frame_bgr, (x + w, y), (x + w, y + corner), color, t)
        cv2.line(frame_bgr, (x, y + h), (x + corner, y + h), color, t); cv2.line(frame_bgr, (x, y + h), (x, y + h - corner), color, t)
        cv2.line(frame_bgr, (x + w, y + h), (x + w - corner, y + h), color, t); cv2.line(frame_bgr, (x + w, y + h), (x + w, y + h - corner), color, t)

        label = f"{result.full_name} ({result.user_id})  {result.confidence_pct:.0f}%" if result.is_known else f"Unknown Person  ({result.confidence_pct:.0f}%)"
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(label, font, 0.54, 2)
        top_y = max(0, y - th - 18)
        cv2.rectangle(frame_bgr, (x, top_y), (x + max(w, tw + 16), top_y + th + 14), color, -1)
        cv2.putText(frame_bgr, label, (x + 8, top_y + th + 6), font, 0.54, (255, 255, 255), 2, cv2.LINE_AA)
        if badge_text:
            (bw, bh), _ = cv2.getTextSize(badge_text, font, 0.48, 2)
            py = min(frame_bgr.shape[0] - bh - 14, y + h + 6)
            cv2.rectangle(frame_bgr, (x, py), (x + bw + 18, py + bh + 12), (30, 41, 59), -1)
            cv2.putText(frame_bgr, badge_text, (x + 9, py + bh + 5), font, 0.48, (255, 255, 255), 2, cv2.LINE_AA)
