"""Dataset management service for storing and counting face image samples."""

from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np

from config.settings import DATASET_DIR, ensure_directories
from utils.logger import get_logger
from utils.validators import sanitize_folder_name

logger = get_logger("services.dataset")
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}


class DatasetService:
    def __init__(self, base_dir: Path | str | None = None) -> None:
        ensure_directories()
        self.base_dir = Path(base_dir) if base_dir else DATASET_DIR
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def get_user_dir(self, user_id: str, create: bool = False) -> Path:
        folder = self.base_dir / sanitize_folder_name(user_id)
        if create:
            folder.mkdir(parents=True, exist_ok=True)
        return folder

    def count_images(self, user_id: str) -> int:
        folder = self.get_user_dir(user_id, create=False)
        if not folder.exists():
            return 0
        return sum(1 for item in folder.iterdir() if item.is_file() and item.suffix.lower() in SUPPORTED_EXTENSIONS)

    def clear_user_dataset(self, user_id: str) -> int:
        folder = self.get_user_dir(user_id, create=False)
        if not folder.exists():
            return 0
        removed = 0
        for item in folder.iterdir():
            if item.is_file():
                item.unlink()
                removed += 1
        logger.info("Cleared %d images for user '%s'.", removed, user_id)
        return removed

    def delete_user_dataset(self, user_id: str) -> None:
        folder = self.get_user_dir(user_id, create=False)
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
            logger.info("Deleted dataset directory for user '%s'.", user_id)

    def save_face_sample(self, user_id: str, face_gray: np.ndarray, index: int) -> Path:
        folder = self.get_user_dir(user_id, create=True)
        target = folder / f"img_{index:03d}.jpg"
        ok = cv2.imwrite(str(target), face_gray, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        if not ok:
            raise OSError(f"Failed to save face image to {target}")
        return target
