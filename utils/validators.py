"""Enterprise input validation helpers."""

from __future__ import annotations

import re
from datetime import datetime

USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,29}$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
PHONE_PATTERN = re.compile(r"^[0-9+\-\s()]{7,20}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_HM_PATTERN = re.compile(r"^\d{2}:\d{2}$")
TIME_HMS_PATTERN = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")


def validate_user_id(user_id: str) -> tuple[bool, str]:
    value = user_id.strip().upper()
    if not value:
        return False, "Employee ID is required."
    if not USER_ID_PATTERN.match(value):
        return False, "Employee ID must be 3–30 characters (letters, digits, hyphens, underscores)."
    return True, value


def validate_full_name(name: str) -> tuple[bool, str]:
    value = " ".join(name.strip().split())
    if len(value) < 2:
        return False, "Full name must contain at least 2 characters."
    if len(value) > 120:
        return False, "Full name must not exceed 120 characters."
    return True, value


def validate_email(email: str) -> tuple[bool, str]:
    value = email.strip().lower()
    if not value:
        return True, ""
    if not EMAIL_PATTERN.match(value):
        return False, "Please enter a valid corporate email address."
    return True, value


def validate_contact(contact: str) -> tuple[bool, str]:
    value = contact.strip()
    if not value:
        return True, ""
    if not PHONE_PATTERN.match(value):
        return False, "Contact number must contain 7–20 valid phone characters."
    if sum(1 for ch in value if ch.isdigit()) < 7:
        return False, "Contact number must contain at least 7 digits."
    return True, value


def validate_date(date_str: str) -> tuple[bool, str]:
    value = date_str.strip()
    if not DATE_PATTERN.match(value):
        return False, "Date must be in YYYY-MM-DD format."
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False, "Please enter a valid calendar date (YYYY-MM-DD)."
    return True, value


def validate_time_hm(time_str: str) -> tuple[bool, str]:
    value = time_str.strip()
    if not TIME_HM_PATTERN.match(value):
        return False, "Time must be in HH:MM (24-hour) format."
    try:
        datetime.strptime(value, "%H:%M")
    except ValueError:
        return False, "Please enter a valid 24-hour time (HH:MM)."
    return True, value


def validate_time_hms(time_str: str) -> tuple[bool, str]:
    value = time_str.strip()
    if not value or value == "—":
        return False, "Time must be in HH:MM or HH:MM:SS format."
    if not TIME_HMS_PATTERN.match(value):
        return False, "Time must be in HH:MM or HH:MM:SS (24-hour) format."
    fmt = "%H:%M:%S" if value.count(":") == 2 else "%H:%M"
    try:
        dt = datetime.strptime(value, fmt)
    except ValueError:
        return False, "Please enter a valid 24-hour time."
    return True, dt.strftime("%H:%M:%S")


def validate_password(password: str) -> tuple[bool, str]:
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return False, "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return False, "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return False, "Password must include at least one number."
    if not re.search(r"[^A-Za-z0-9]", password):
        return False, "Password must include at least one special character (e.g., @, #, $)."
    return True, password


def sanitize_folder_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", value.strip())
