"""Laptop-friendly Haar face detector with relaxed indoor quality checks & optional eye/liveness checks."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from config.settings import FACE_IMAGE_SIZE, MIN_FACE_SIZE
from utils.logger import get_logger

logger = get_logger("services.face_detector")


@dataclass(frozen=True)
class QualityReport:
    sharpness: float
    brightness: float
    eyes_detected: int
    is_acceptable: bool
    message: str


class FaceDetector:
    def __init__(self, min_size: tuple[int, int] = MIN_FACE_SIZE) -> None:
        self.min_size = min_size
        face_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        eye_path = cv2.data.haarcascades + "haarcascade_eye.xml"
        self.cascade = cv2.CascadeClassifier(face_path)
        if self.cascade.empty():
            raise RuntimeError(f"Failed to load Haar face cascade from {face_path}")
        self.eye_cascade = cv2.CascadeClassifier(eye_path)
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        self._prev_roi_small: np.ndarray | None = None
        self._static_streak: int = 0

    def detect_faces(
        self,
        frame_bgr: np.ndarray,
        scale_factor: float = 1.15,
        min_neighbors: int = 4,
    ) -> tuple[list[tuple[int, int, int, int]], np.ndarray]:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        gray_eq = self._clahe.apply(gray)
        faces = self.cascade.detectMultiScale(
            gray_eq,
            scaleFactor=scale_factor,
            minNeighbors=min_neighbors,
            minSize=self.min_size,
            flags=cv2.CASCADE_SCALE_IMAGE,
        )
        boxes = [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]
        boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
        return boxes, gray

    def count_eyes(self, face_gray: np.ndarray) -> int:
        if self.eye_cascade.empty():
            return 2
        upper = face_gray[: max(1, int(face_gray.shape[0] * 0.62)), :]
        eyes = self.eye_cascade.detectMultiScale(upper, scaleFactor=1.12, minNeighbors=3, minSize=(16, 16))
        return len(eyes)

    def check_liveness_motion(self, face_gray: np.ndarray, min_diff: float = 0.35, grace_frames: int = 8) -> bool:
        """Gentle motion check so a live user sitting briefly still isn't falsely rejected."""
        small = cv2.resize(face_gray, (64, 64), interpolation=cv2.INTER_AREA).astype(np.float32)
        if self._prev_roi_small is None:
            self._prev_roi_small = small
            self._static_streak = 0
            return True
        diff = float(np.mean(np.abs(small - self._prev_roi_small)))
        self._prev_roi_small = small
        if diff >= min_diff:
            self._static_streak = 0
            return True
        self._static_streak += 1
        return self._static_streak <= grace_frames

    def reset_liveness(self) -> None:
        self._prev_roi_small = None
        self._static_streak = 0

    def extract_face_roi(
        self,
        gray_frame: np.ndarray,
        bbox: tuple[int, int, int, int],
        output_size: tuple[int, int] = FACE_IMAGE_SIZE,
        margin_ratio: float = 0.08,
    ) -> np.ndarray:
        x, y, w, h = bbox
        img_h, img_w = gray_frame.shape[:2]
        pad_x = int(w * margin_ratio)
        pad_y = int(h * margin_ratio)
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(img_w, x + w + pad_x)
        y2 = min(img_h, y + h + pad_y)
        crop = gray_frame[y1:y2, x1:x2]
        if crop.size == 0:
            crop = gray_frame[y : y + h, x : x + w]
        resized = cv2.resize(crop, output_size, interpolation=cv2.INTER_AREA)
        return self._clahe.apply(resized)

    def assess_quality(
        self,
        face_gray: np.ndarray,
        min_sharpness: float = 12.0,
        require_eyes: bool = False,
        strict: bool = False,
    ) -> QualityReport:
        """Evaluate face crop quality tuned so standard laptop webcams capture smoothly."""
        sharpness = float(cv2.Laplacian(face_gray, cv2.CV_64F).var())
        brightness = float(np.mean(face_gray))
        check_eyes = bool(require_eyes and strict)
        eyes = self.count_eyes(face_gray) if check_eyes else 2
        eff_sharp = 28.0 if strict else min_sharpness
        low_bright = 40.0 if strict else 25.0
        high_bright = 230.0 if strict else 245.0

        if brightness < low_bright:
            return QualityReport(sharpness, brightness, eyes, False, f"Too dark ({brightness:.0f}) — add light")
        if brightness > high_bright:
            return QualityReport(sharpness, brightness, eyes, False, f"Too bright ({brightness:.0f}) — reduce glare")
        if sharpness < eff_sharp:
            return QualityReport(sharpness, brightness, eyes, False, f"Soft focus ({sharpness:.0f}) — hold steady")
        if check_eyes and eyes < 1:
            return QualityReport(sharpness, brightness, eyes, False, "Look directly at camera")
        return QualityReport(sharpness, brightness, eyes, True, "Good quality")
