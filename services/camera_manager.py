"""Fast, non-blocking laptop webcam manager (single-pass probe, black-frame warning, DSHOW/MSMF)."""

from __future__ import annotations

import platform
import threading
import time
from typing import Any

import cv2
import numpy as np

from utils.logger import get_logger

logger = get_logger("services.camera")


class CameraManager:
    """Safely opens, validates non-black frames, reads, and releases laptop webcams quickly."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        preferred_backend: str = "AUTO",
    ) -> None:
        self.camera_index = int(camera_index)
        self.width = int(width)
        self.height = int(height)
        self.preferred_backend = (preferred_backend or "AUTO").strip().upper()
        self.active_backend: str = "NONE"
        self.last_brightness: float = 0.0
        self.consecutive_failures: int = 0
        self._cap: cv2.VideoCapture | None = None
        self._lock = threading.Lock()
        self._is_open = False

    @property
    def is_open(self) -> bool:
        with self._lock:
            return bool(self._is_open and self._cap is not None and self._cap.isOpened())

    def _candidate_backends(self) -> list[tuple[int, str]]:
        if platform.system() != "Windows":
            return [(cv2.CAP_ANY, "Auto")]
        mapping = {
            "DSHOW": (cv2.CAP_DSHOW, "DirectShow"),
            "DIRECTSHOW": (cv2.CAP_DSHOW, "DirectShow"),
            "MSMF": (cv2.CAP_MSMF, "MediaFoundation"),
            "MEDIAFOUNDATION": (cv2.CAP_MSMF, "MediaFoundation"),
        }
        # Notice on this Windows laptop DirectShow actually returns frames (saw_frame=True)
        # while MSMF hung/returned False, so try DirectShow FIRST, then MediaFoundation!
        ordered = [
            (cv2.CAP_DSHOW, "DirectShow"),
            (cv2.CAP_MSMF, "MediaFoundation"),
        ]
        if self.preferred_backend in mapping:
            pref = mapping[self.preferred_backend]
            return [pref] + [b for b in ordered if b[0] != pref[0]]
        return ordered

    @staticmethod
    def _is_usable_frame(frame: np.ndarray | None) -> tuple[bool, float, float]:
        if frame is None or frame.size == 0:
            return False, 0.0, 0.0
        mean_val = float(np.mean(frame))
        std_val = float(np.std(frame))
        return (mean_val > 4.0 and std_val > 1.5), mean_val, std_val

    def open(self, auto_fallback: bool = True) -> tuple[bool, str]:
        """Single-pass fast probe across configured index (and alternates if auto_fallback=True)."""
        with self._lock:
            if self._cap is not None and self._cap.isOpened():
                self._is_open = True
                return True, f"Camera already open ({self.active_backend})."

            candidates = [self.camera_index]
            if auto_fallback:
                for alt in (0, 1):
                    if alt not in candidates:
                        candidates.append(alt)

            # Save a dark-but-working feed during the SINGLE pass so we never re-probe twice!
            dark_backup: tuple[cv2.VideoCapture, int, str, float] | None = None

            for idx in candidates:
                for backend_id, backend_name in self._candidate_backends():
                    cap: cv2.VideoCapture | None = None
                    try:
                        cap = cv2.VideoCapture(idx, backend_id)
                        if cap is None or not cap.isOpened():
                            if cap is not None:
                                cap.release()
                            continue

                        try:
                            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        except Exception:
                            pass

                        usable = False
                        saw_any = False
                        best_mean = 0.0
                        best_std = 0.0
                        # Fast 5-frame warmup (no 16-second hang!)
                        for _ in range(5):
                            ok, frame = cap.read()
                            if ok and frame is not None and frame.size > 0:
                                saw_any = True
                                ok_img, m, s = self._is_usable_frame(frame)
                                if m >= best_mean:
                                    best_mean, best_std = m, s
                                if ok_img:
                                    usable = True
                                    break
                            time.sleep(0.03)

                        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                        logger.info(
                            "Probe cam=%d backend=%s size=%dx%d saw_frame=%s usable=%s mean=%.1f std=%.1f",
                            idx, backend_name, w, h, saw_any, usable, best_mean, best_std,
                        )

                        if usable:
                            if dark_backup is not None:
                                try:
                                    dark_backup[0].release()
                                except Exception:
                                    pass
                            self._cap = cap
                            self.camera_index = idx
                            self.active_backend = backend_name
                            self.last_brightness = best_mean
                            self.consecutive_failures = 0
                            self._is_open = True
                            return True, f"Webcam #{idx} via {backend_name} (bright={best_mean:.0f})"

                        if saw_any and dark_backup is None:
                            dark_backup = (cap, idx, backend_name, best_mean)
                            continue

                        cap.release()
                    except Exception as exc:
                        logger.warning("Open failed on cam %d (%s): %s", idx, backend_name, exc)
                        if cap is not None:
                            try:
                                cap.release()
                            except Exception:
                                pass

            # Use the dark-but-connected webcam immediately so user gets instant visual feedback
            if dark_backup is not None:
                cap, idx, backend_name, mean_b = dark_backup
                self._cap = cap
                self.camera_index = idx
                self.active_backend = backend_name
                self.last_brightness = mean_b
                self.consecutive_failures = 0
                self._is_open = True
                logger.warning("Opened DARK/BLACK webcam #%d via %s (mean=%.1f).", idx, backend_name, mean_b)
                return (
                    True,
                    f"BLACK FEED (bright={mean_b:.0f}) on #{idx} {backend_name} — Press F10 / Fn+F10 or open camera shutter!",
                )

            self._cap = None
            self._is_open = False
            self.active_backend = "NONE"
            return (
                False,
                "Unable to access any laptop webcam.\n\n"
                "ASUS / Windows Laptop Checklist:\n"
                "1. Press F10 or Fn + F10 (camera enable key) & open physical shutter.\n"
                "2. Close Zoom, Teams, Camera app, or browser tabs.\n"
                "3. Settings → Privacy & security → Camera → allow desktop apps.\n"
                "4. Test in Windows Camera app first to confirm hardware works.",
            )

    def read_frame(self, mirror: bool = True) -> np.ndarray | None:
        with self._lock:
            if self._cap is None or not self._cap.isOpened():
                self.consecutive_failures += 1
                return None
            try:
                ok, frame = self._cap.read()
                if not ok or frame is None or frame.size == 0:
                    self.consecutive_failures += 1
                    return None
                self.consecutive_failures = 0
                self.last_brightness = float(np.mean(frame))
                if mirror:
                    frame = cv2.flip(frame, 1)
                return frame
            except Exception as exc:
                self.consecutive_failures += 1
                logger.warning("Frame read error: %s", exc)
                return None

    def release(self) -> None:
        with self._lock:
            self._is_open = False
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception as exc:
                    logger.warning("Error releasing camera: %s", exc)
                finally:
                    self._cap = None
            self.active_backend = "NONE"
            logger.info("Webcam index %d released.", self.camera_index)

    @classmethod
    def probe_available_cameras(cls, max_index: int = 2) -> list[int]:
        available: list[int] = []
        backends = [(cv2.CAP_DSHOW, "DSHOW"), (cv2.CAP_MSMF, "MSMF")] if platform.system() == "Windows" else [(cv2.CAP_ANY, "AUTO")]
        for idx in range(max_index + 1):
            for backend_id, _ in backends:
                cap: Any = None
                try:
                    cap = cv2.VideoCapture(idx, backend_id)
                    if cap is not None and cap.isOpened():
                        ok, frame = cap.read()
                        if ok and frame is not None and frame.size > 0:
                            available.append(idx)
                            break
                except Exception:
                    pass
                finally:
                    if cap is not None:
                        try:
                            cap.release()
                        except Exception:
                            pass
        return sorted(set(available))
