"""Enterprise authentication service with bcrypt hashing, RBAC, and account lockout."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from config.settings import LOCKOUT_MINUTES, MAX_FAILED_LOGINS, ROLES
from database.repository import AttendanceRepository, DuplicateRecordError
from utils.logger import get_logger
from utils.validators import validate_email, validate_password

logger = get_logger("services.auth")

try:
    import bcrypt
    _HAS_BCRYPT = True
except ImportError:
    _HAS_BCRYPT = False


def hash_password(password: str) -> str:
    if _HAS_BCRYPT:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    if stored_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iter_str, salt, expected_hex = stored_hash.split("$", 3)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iter_str))
            return hmac.compare_digest(dk.hex(), expected_hex)
        except Exception:
            return False
    if _HAS_BCRYPT:
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
        except Exception:
            return False
    return False


class AuthService:
    def __init__(self, repo: AttendanceRepository) -> None:
        self.repo = repo

    def authenticate(self, username: str, password: str) -> tuple[bool, str, dict | None]:
        uname = username.strip()
        if not uname or not password:
            return False, "Please enter both username and password.", None
        admin = self.repo.get_admin_by_username(uname)
        if not admin:
            return False, "Invalid username or password.", None
        if not int(admin.get("is_active", 1)):
            return False, "This account has been deactivated. Contact Super Admin.", None

        locked_until_str = (admin.get("locked_until") or "").strip()
        if locked_until_str:
            try:
                locked_until = datetime.strptime(locked_until_str, "%Y-%m-%d %H:%M:%S")
                if datetime.now() < locked_until:
                    rem = max(1, int((locked_until - datetime.now()).total_seconds() // 60) + 1)
                    return False, f"Account locked due to repeated failures. Try again in {rem} min.", None
            except ValueError:
                pass

        if not verify_password(password, admin["password_hash"]):
            attempts = int(admin.get("failed_attempts", 0)) + 1
            if attempts >= MAX_FAILED_LOGINS:
                lock_str = (datetime.now() + timedelta(minutes=LOCKOUT_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
                self.repo.record_login_failure(uname, attempts, lock_str)
                self.repo.log_audit(uname, "ACCOUNT_LOCKED", f"Locked {LOCKOUT_MINUTES}m after {attempts} failures.", role=admin.get("role", ""), entity="admins")
                return False, f"Too many failed attempts. Account locked for {LOCKOUT_MINUTES} minutes.", None
            self.repo.record_login_failure(uname, attempts, "")
            return False, f"Invalid username or password. ({MAX_FAILED_LOGINS - attempts} attempt(s) left)", None

        self.repo.record_login_success(uname)
        role = str(admin.get("role") or "HR_ADMIN")
        self.repo.log_audit(uname, "LOGIN", "Authenticated into enterprise console.", role=role, entity="auth")
        return True, "Authentication successful.", {"admin_id": admin["admin_id"], "username": admin["username"], "full_name": admin.get("full_name", uname), "email": admin.get("email", ""), "role": role}

    def verify_admin_authorization(self, username: str, password: str) -> bool:
        admin = self.repo.get_admin_by_username(username.strip())
        return bool(admin and int(admin.get("is_active", 1)) and verify_password(password, admin["password_hash"]))

    def change_password(self, username: str, current_password: str, new_password: str) -> tuple[bool, str]:
        admin = self.repo.get_admin_by_username(username.strip())
        if not admin:
            return False, "Admin account not found."
        if not verify_password(current_password, admin["password_hash"]):
            return False, "Current password is incorrect."
        ok, msg = validate_password(new_password)
        if not ok:
            return False, msg
        if current_password == new_password:
            return False, "New password must differ from current password."
        if self.repo.update_admin_password(username, hash_password(new_password)):
            self.repo.log_audit(username, "PASSWORD_CHANGE", "Updated account password.", role=admin.get("role", ""), entity="admins")
            return True, "Password updated successfully."
        return False, "Failed to update password."

    def create_admin_account(self, actor_username: str, actor_role: str, username: str, full_name: str, email: str, role: str, password: str) -> tuple[bool, str]:
        if actor_role.upper() != "SUPER_ADMIN":
            return False, "Only SUPER_ADMIN can create administrator accounts."
        uname = username.strip()
        if len(uname) < 3:
            return False, "Username must be at least 3 characters."
        role_upper = role.strip().upper()
        if role_upper not in ROLES:
            return False, f"Invalid role. Choose from: {', '.join(ROLES)}."
        ok_em, email_val = validate_email(email)
        if not ok_em:
            return False, email_val
        ok_pw, msg_pw = validate_password(password)
        if not ok_pw:
            return False, msg_pw
        try:
            self.repo.create_admin(uname, hash_password(password), full_name, email_val, role_upper)
            self.repo.log_audit(actor_username, "CREATE_ADMIN", f"Created {role_upper} '{uname}'.", role=actor_role, entity="admins")
            return True, f"Account '{uname}' ({role_upper}) created successfully."
        except DuplicateRecordError as exc:
            return False, str(exc)
