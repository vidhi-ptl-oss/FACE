"""LBPH face recognition model trainer with label mapping and metadata persistence."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from config.settings import (
    DATASET_DIR, FACE_IMAGE_SIZE, LABEL_MAP_PATH, LBPH_GRID_X, LBPH_GRID_Y,
    LBPH_NEIGHBORS, LBPH_RADIUS, MODEL_META_PATH, MODEL_PATH, ensure_directories,
)
from database.repository import AttendanceRepository
from services.dataset_service import SUPPORTED_EXTENSIONS
from utils.logger import get_logger
from utils.validators import sanitize_folder_name

logger = get_logger("services.trainer")


@dataclass(frozen=True)
class TrainingResult:
    success: bool
    message: str
    users_trained: int = 0
    images_trained: int = 0
    skipped_images: int = 0
    model_path: str = ""
    trained_at: str = ""
    duration_sec: float = 0.0


def ensure_lbph_available() -> None:
    if not hasattr(cv2, "face") or not hasattr(cv2.face, "LBPHFaceRecognizer_create"):
        raise RuntimeError(
            "OpenCV LBPH recognizer is missing. Install 'opencv-contrib-python' "
            "(and uninstall plain 'opencv-python' if both are present)."
        )


class ModelTrainer:
    def __init__(
        self,
        repo: AttendanceRepository,
        dataset_dir: Path | str | None = None,
        model_path: Path | str | None = None,
        label_map_path: Path | str | None = None,
        meta_path: Path | str | None = None,
    ) -> None:
        ensure_directories()
        self.repo = repo
        self.dataset_dir = Path(dataset_dir) if dataset_dir else DATASET_DIR
        self.model_path = Path(model_path) if model_path else MODEL_PATH
        self.label_map_path = Path(label_map_path) if label_map_path else LABEL_MAP_PATH
        self.meta_path = Path(meta_path) if meta_path else MODEL_META_PATH

    def load_metadata(self) -> dict | None:
        if not self.meta_path.exists():
            return None
        try:
            return json.loads(self.meta_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def train(self, progress_cb: Callable[[float, str], None] | None = None) -> TrainingResult:
        start_time = datetime.now()

        def emit(pct: float, msg: str) -> None:
            if progress_cb is not None:
                progress_cb(pct, msg)

        try:
            ensure_lbph_available()
        except RuntimeError as exc:
            return TrainingResult(False, str(exc))

        users = self.repo.list_users(active_only=True)
        if not users:
            return TrainingResult(False, "No active employees found. Please onboard employees first.")

        emit(5.0, f"Scanning biometric datasets for {len(users)} employee(s)...")
        faces: list[np.ndarray] = []
        labels: list[int] = []
        label_map: dict[str, dict[str, str]] = {}
        skipped = 0
        trained_users = 0
        next_label = 1

        for idx, user in enumerate(users):
            uid = user["user_id"]
            full_name = user["full_name"]
            candidates = []
            stored = (user.get("face_dataset_path") or "").strip()
            if stored:
                candidates.append(Path(stored))
            candidates.append(self.dataset_dir / sanitize_folder_name(uid))
            folder = next((p for p in candidates if p.exists() and p.is_dir()), None)
            if folder is None:
                emit(5.0 + (idx + 1) / max(len(users), 1) * 65.0, f"Skipping {full_name} ({uid}): no dataset folder.")
                continue

            image_files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
            user_loaded = 0
            for img_path in image_files:
                img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
                if img is None or img.size == 0:
                    skipped += 1
                    continue
                if (img.shape[1], img.shape[0]) != FACE_IMAGE_SIZE:
                    img = cv2.resize(img, FACE_IMAGE_SIZE, interpolation=cv2.INTER_AREA)
                faces.append(img)
                labels.append(next_label)
                user_loaded += 1

            if user_loaded > 0:
                label_map[str(next_label)] = {
                    "user_id": uid,
                    "full_name": full_name,
                    "department": user.get("department", ""),
                    "images": str(user_loaded),
                }
                trained_users += 1
                next_label += 1
                emit(5.0 + (idx + 1) / max(len(users), 1) * 65.0, f"Loaded {user_loaded} images for {full_name} ({uid}).")

        if not faces:
            return TrainingResult(False, "No valid face images found. Capture biometric samples first.", skipped_images=skipped)

        emit(78.0, f"Training LBPH model on {len(faces)} face images across {trained_users} employee(s)...")
        try:
            recognizer = cv2.face.LBPHFaceRecognizer_create(
                radius=LBPH_RADIUS, neighbors=LBPH_NEIGHBORS, grid_x=LBPH_GRID_X, grid_y=LBPH_GRID_Y
            )
            recognizer.train(faces, np.array(labels, dtype=np.int32))
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            recognizer.write(str(self.model_path))
            self.label_map_path.write_text(json.dumps(label_map, indent=2, ensure_ascii=False), encoding="utf-8")

            trained_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            duration = round((datetime.now() - start_time).total_seconds(), 2)
            meta = {
                "trained_at": trained_at, "users_trained": trained_users, "images_trained": len(faces),
                "skipped_images": skipped, "duration_sec": duration, "model_path": str(self.model_path),
                "algorithm": "LBPH", "params": {"radius": LBPH_RADIUS, "neighbors": LBPH_NEIGHBORS, "grid_x": LBPH_GRID_X, "grid_y": LBPH_GRID_Y},
            }
            self.meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            emit(100.0, f"Training complete! Saved {self.model_path.name}.")
            return TrainingResult(True, f"Trained on {trained_users} employee(s) and {len(faces)} image(s).", trained_users, len(faces), skipped, str(self.model_path), trained_at, duration)
        except Exception as exc:
            logger.exception("LBPH training failed: %s", exc)
            return TrainingResult(False, f"Model training failed: {exc}")
