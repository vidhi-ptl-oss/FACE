"""Centralized enterprise configuration for VisionAttend AI — MNC Enterprise Edition."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

BASE_DIR: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = BASE_DIR / "data"
DATASET_DIR: Path = DATA_DIR / "dataset"
MODELS_DIR: Path = DATA_DIR / "models"
REPORTS_DIR: Path = DATA_DIR / "reports"
LOGS_DIR: Path = DATA_DIR / "logs"
BACKUPS_DIR: Path = DATA_DIR / "backups"

MODEL_PATH: Path = MODELS_DIR / "lbph_model.yml"
LABEL_MAP_PATH: Path = MODELS_DIR / "label_map.json"
MODEL_META_PATH: Path = MODELS_DIR / "model_meta.json"
LOG_FILE_PATH: Path = LOGS_DIR / "app.log"

DB_BACKEND: str = os.getenv("DB_BACKEND", "sqlite").strip().lower()
SQLITE_DB_PATH: Path = Path(os.getenv("SQLITE_DB_PATH", str(DATA_DIR / "attendance_enterprise.db")))
if not SQLITE_DB_PATH.is_absolute():
    SQLITE_DB_PATH = BASE_DIR / SQLITE_DB_PATH

MYSQL_CONFIG: dict[str, object] = {
    "host": os.getenv("MYSQL_HOST", "localhost"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", ""),
    "database": os.getenv("MYSQL_DATABASE", "visionattend_mnc"),
}

APP_NAME: str = os.getenv("APP_TITLE", "VisionAttend AI — Enterprise Workforce Attendance System")
APP_SHORT_NAME: str = "VisionAttend Enterprise"
APP_VERSION: str = "2.1.0"
DEFAULT_COMPANY_NAME: str = os.getenv("COMPANY_NAME", "GlobalTech Solutions Pvt. Ltd.")
DEFAULT_BRANCH: str = os.getenv("DEFAULT_BRANCH", "Ahmedabad HQ")

DEFAULT_ADMIN_USERNAME: str = "admin"
DEFAULT_ADMIN_PASSWORD: str = "Admin@1234"
DEFAULT_ADMIN_ROLE: str = "SUPER_ADMIN"
MAX_FAILED_LOGINS: int = 5
LOCKOUT_MINUTES: int = 15

ROLES: list[str] = ["SUPER_ADMIN", "HR_ADMIN", "MANAGER"]
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "SUPER_ADMIN": {
        "dashboard", "employees", "capture", "training", "kiosk",
        "records", "leaves", "shifts", "reports", "settings",
        "manage_admins", "regularize_attendance", "delete_employee", "backup_db",
    },
    "HR_ADMIN": {
        "dashboard", "employees", "capture", "training", "kiosk",
        "records", "leaves", "shifts", "reports", "settings",
        "regularize_attendance", "backup_db",
    },
    "MANAGER": {
        "dashboard", "employees", "kiosk", "records", "leaves", "reports", "settings",
    },
}

# Laptop-friendly vision & biometric defaults
DEFAULT_CAMERA_INDEX: int = int(os.getenv("CAMERA_INDEX", "0"))
DEFAULT_LBPH_THRESHOLD: float = float(os.getenv("LBPH_THRESHOLD", "68.0"))
DEFAULT_SAMPLES_PER_USER: int = int(os.getenv("SAMPLES_PER_USER", "40"))
DEFAULT_CONFIRMATION_FRAMES: int = int(os.getenv("CONFIRMATION_FRAMES", "3"))
DEFAULT_CHECKOUT_MIN_MINUTES: int = int(os.getenv("CHECKOUT_MIN_MINUTES", "5"))
FACE_IMAGE_SIZE: tuple[int, int] = (200, 200)
MIN_FACE_SIZE: tuple[int, int] = (70, 70)
CAPTURE_INTERVAL_MS: int = 140
LBPH_RADIUS: int = 1
LBPH_NEIGHBORS: int = 8
LBPH_GRID_X: int = 8
LBPH_GRID_Y: int = 8

# Defaults tuned for built-in Windows laptop webcams:
# require_eye_check = "0" so glasses/tilt/indoor lighting never block Auto Capture
DEFAULT_APP_SETTINGS: dict[str, str] = {
    "institution_name": DEFAULT_COMPANY_NAME,
    "default_branch": DEFAULT_BRANCH,
    "camera_index": str(DEFAULT_CAMERA_INDEX),
    "lbph_threshold": str(DEFAULT_LBPH_THRESHOLD),
    "samples_per_user": str(DEFAULT_SAMPLES_PER_USER),
    "confirmation_frames": str(DEFAULT_CONFIRMATION_FRAMES),
    "recognition_cooldown_sec": "6",
    "checkout_min_minutes": str(DEFAULT_CHECKOUT_MIN_MINUTES),
    "require_eye_check": "0",
    "liveness_check": "0",
    "sound_enabled": "1",
    "work_week_days": "Mon-Fri",
}

DEPARTMENTS: list[str] = [
    "Engineering",
    "AI & Data Science",
    "Cloud & DevOps",
    "Product Management",
    "Quality Assurance",
    "Cybersecurity",
    "Finance & Accounts",
    "Human Resources",
    "Sales & Marketing",
    "Operations",
    "Administration",
]

BRANCHES: list[str] = [
    "Ahmedabad HQ",
    "Bengaluru Tech Park",
    "Mumbai Corporate",
    "Pune Development Center",
    "Hyderabad Campus",
    "Gurugram Office",
    "Remote / Hybrid",
]

LEAVE_TYPES: list[str] = [
    "Casual Leave",
    "Sick Leave",
    "Earned Leave",
    "Work From Home",
    "Maternity / Paternity",
    "Unpaid Leave",
]

DEFAULT_SHIFTS: list[dict[str, object]] = [
    {"shift_name": "General Shift", "start_time": "09:00", "end_time": "18:00", "grace_minutes": 15, "full_day_hours": 8.0, "half_day_hours": 4.0},
    {"shift_name": "Morning Shift", "start_time": "06:00", "end_time": "14:00", "grace_minutes": 10, "full_day_hours": 7.5, "half_day_hours": 4.0},
    {"shift_name": "Afternoon Shift", "start_time": "14:00", "end_time": "22:00", "grace_minutes": 10, "full_day_hours": 7.5, "half_day_hours": 4.0},
    {"shift_name": "Night Shift", "start_time": "22:00", "end_time": "06:00", "grace_minutes": 15, "full_day_hours": 7.5, "half_day_hours": 4.0},
]


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role.upper(), set())


def ensure_directories() -> None:
    for directory in (DATA_DIR, DATASET_DIR, MODELS_DIR, REPORTS_DIR, LOGS_DIR, BACKUPS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
