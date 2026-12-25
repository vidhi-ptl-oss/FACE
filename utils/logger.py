"""Application-wide rotating file and console logging setup."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from config.settings import LOG_FILE_PATH, ensure_directories

_CONFIGURED = False


def get_logger(name: str = "visionattend") -> logging.Logger:
    global _CONFIGURED
    ensure_directories()

    root = logging.getLogger("visionattend")
    if not _CONFIGURED:
        root.setLevel(logging.INFO)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler = RotatingFileHandler(LOG_FILE_PATH, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        root.addHandler(console_handler)

        root.propagate = False
        _CONFIGURED = True

    if name == "visionattend" or name.startswith("visionattend."):
        return logging.getLogger(name)
    return logging.getLogger(f"visionattend.{name}")
