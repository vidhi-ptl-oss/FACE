"""Enterprise repository for RBAC admins, employees, shifts, holidays, leaves, attendance, and audit logs."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from database.connection import DatabaseError, DatabaseManager


class DuplicateRecordError(DatabaseError):
    """Raised when attempting to insert a duplicate record."""


class AttendanceRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _now_ts() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Admins / RBAC
    def get_admin_by_username(self, username: str) -> dict[str, Any] | None:
        return self.db.fetch_one(
            """SELECT admin_id, username, full_name, email, role, password_hash,
                      is_active, failed_attempts, locked_until, last_login, created_at
               FROM admins WHERE username = ?""",
            (username.strip(),),
        )

    def create_admin(self, username: str, password_hash: str, full_name: str = "HR User", email: str = "", role: str = "HR_ADMIN") -> int:
        uname = username.strip()
        if self.get_admin_by_username(uname):
            raise DuplicateRecordError(f"Admin username '{uname}' already exists.")
        return self.db.execute_insert(
            "INSERT INTO admins (username, full_name, email, role, password_hash, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (uname, full_name.strip(), email.strip().lower(), role.strip().upper(), password_hash, self._now_ts()),
        )

    def update_admin_password(self, username: str, new_password_hash: str) -> bool:
        return self.db.execute("UPDATE admins SET password_hash = ? WHERE username = ?", (new_password_hash, username.strip())) > 0

    def record_login_failure(self, username: str, failed_attempts: int, locked_until: str = "") -> None:
        self.db.execute("UPDATE admins SET failed_attempts = ?, locked_until = ? WHERE username = ?", (int(failed_attempts), locked_until, username.strip()))

    def record_login_success(self, username: str) -> None:
        self.db.execute("UPDATE admins SET failed_attempts = 0, locked_until = '', last_login = ? WHERE username = ?", (self._now_ts(), username.strip()))

    def list_admins(self) -> list[dict[str, Any]]:
        return self.db.fetch_all("SELECT admin_id, username, full_name, email, role, is_active, last_login, created_at FROM admins ORDER BY admin_id ASC")

    # Shifts
    def list_shifts(self, active_only: bool = True) -> list[dict[str, Any]]:
        where = "WHERE is_active = 1" if active_only else ""
        return self.db.fetch_all(f"SELECT shift_id, shift_name, start_time, end_time, grace_minutes, full_day_hours, half_day_hours, is_active, created_at FROM shifts {where} ORDER BY start_time ASC, shift_name ASC")

    def get_shift_by_name(self, shift_name: str) -> dict[str, Any] | None:
        return self.db.fetch_one("SELECT shift_id, shift_name, start_time, end_time, grace_minutes, full_day_hours, half_day_hours, is_active, created_at FROM shifts WHERE shift_name = ?", (shift_name.strip(),))

    def add_shift(self, shift_name: str, start_time: str, end_time: str, grace_minutes: int = 15, full_day_hours: float = 8.0, half_day_hours: float = 4.0) -> int:
        if self.get_shift_by_name(shift_name):
            raise DuplicateRecordError(f"Shift '{shift_name}' already exists.")
        return self.db.execute_insert(
            "INSERT INTO shifts (shift_name, start_time, end_time, grace_minutes, full_day_hours, half_day_hours, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (shift_name.strip(), start_time.strip(), end_time.strip(), int(grace_minutes), float(full_day_hours), float(half_day_hours), self._now_ts()),
        )

    def update_shift(self, shift_id: int, shift_name: str, start_time: str, end_time: str, grace_minutes: int, full_day_hours: float, half_day_hours: float) -> bool:
        return self.db.execute(
            "UPDATE shifts SET shift_name = ?, start_time = ?, end_time = ?, grace_minutes = ?, full_day_hours = ?, half_day_hours = ? WHERE shift_id = ?",
            (shift_name.strip(), start_time.strip(), end_time.strip(), int(grace_minutes), float(full_day_hours), float(half_day_hours), int(shift_id)),
        ) > 0

    def delete_shift(self, shift_id: int) -> bool:
        return self.db.execute("DELETE FROM shifts WHERE shift_id = ?", (int(shift_id),)) > 0

    # Employees
    def _default_shift_id(self) -> int | None:
        row = self.db.fetch_one("SELECT shift_id FROM shifts WHERE is_active = 1 ORDER BY shift_id ASC LIMIT 1")
        return int(row["shift_id"]) if row else None

    def add_user(
        self,
        user_id: str,
        full_name: str,
        department: str,
        course: str,
        contact_number: str = "",
        face_dataset_path: str = "",
        email: str = "",
        branch: str = "Ahmedabad HQ",
        shift_id: int | None = None,
        date_of_joining: str = "",
    ) -> None:
        uid = user_id.strip().upper()
        if self.get_user(uid):
            raise DuplicateRecordError(f"Employee ID '{uid}' is already registered.")
        now = self._now_ts()
        resolved_shift = shift_id if shift_id is not None else self._default_shift_id()
        doj = date_of_joining.strip() or datetime.now().strftime("%Y-%m-%d")
        self.db.execute(
            """INSERT INTO users (user_id, full_name, email, department, course, branch, shift_id,
                                  contact_number, date_of_joining, is_active, face_dataset_path, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)""",
            (uid, full_name.strip(), email.strip().lower(), department.strip(), course.strip(), branch.strip() or "Ahmedabad HQ", resolved_shift, contact_number.strip(), doj, face_dataset_path.strip(), now, now),
        )

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        return self.db.fetch_one(
            """SELECT u.user_id, u.full_name, u.email, u.department, u.course, u.branch, u.shift_id,
                      COALESCE(s.shift_name, 'General Shift') AS shift_name,
                      COALESCE(s.start_time, '09:00') AS shift_start,
                      COALESCE(s.end_time, '18:00') AS shift_end,
                      COALESCE(s.grace_minutes, 15) AS grace_minutes,
                      COALESCE(s.full_day_hours, 8.0) AS full_day_hours,
                      COALESCE(s.half_day_hours, 4.0) AS half_day_hours,
                      u.contact_number, u.date_of_joining, u.is_active,
                      u.face_dataset_path, u.created_at, u.updated_at
               FROM users u LEFT JOIN shifts s ON u.shift_id = s.shift_id WHERE u.user_id = ?""",
            (user_id.strip().upper(),),
        )

    def update_user(
        self,
        user_id: str,
        full_name: str,
        department: str,
        course: str,
        contact_number: str = "",
        face_dataset_path: str | None = None,
        email: str | None = None,
        branch: str | None = None,
        shift_id: int | None = None,
        date_of_joining: str | None = None,
        is_active: bool | None = None,
    ) -> bool:
        existing = self.get_user(user_id)
        if not existing:
            return False
        uid = existing["user_id"]
        affected = self.db.execute(
            """UPDATE users SET full_name = ?, email = ?, department = ?, course = ?, branch = ?,
                      shift_id = ?, contact_number = ?, date_of_joining = ?, is_active = ?,
                      face_dataset_path = ?, updated_at = ? WHERE user_id = ?""",
            (
                full_name.strip(),
                existing["email"] if email is None else email.strip().lower(),
                department.strip(),
                course.strip(),
                existing["branch"] if branch is None else branch.strip(),
                existing["shift_id"] if shift_id is None else shift_id,
                contact_number.strip(),
                existing["date_of_joining"] if date_of_joining is None else date_of_joining.strip(),
                existing["is_active"] if is_active is None else (1 if is_active else 0),
                existing["face_dataset_path"] if face_dataset_path is None else face_dataset_path.strip(),
                self._now_ts(),
                uid,
            ),
        )
        if affected > 0:
            self.db.execute("UPDATE attendance SET name = ? WHERE user_id = ?", (full_name.strip(), uid))
        return affected > 0

    def update_user_dataset_path(self, user_id: str, dataset_path: str) -> bool:
        return self.db.execute("UPDATE users SET face_dataset_path = ?, updated_at = ? WHERE user_id = ?", (dataset_path.strip(), self._now_ts(), user_id.strip().upper())) > 0

    def delete_user(self, user_id: str) -> bool:
        return self.db.execute("DELETE FROM users WHERE user_id = ?", (user_id.strip().upper(),)) > 0

    def list_users(self, search: str = "", department: str = "", branch: str = "", active_only: bool = True) -> list[dict[str, Any]]:
        clauses, params = [], []
        if active_only:
            clauses.append("u.is_active = 1")
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(u.user_id LIKE ? OR u.full_name LIKE ? OR u.course LIKE ? OR u.email LIKE ?)")
            params.extend([like, like, like, like])
        if department.strip() and department.strip().lower() != "all":
            clauses.append("u.department = ?")
            params.append(department.strip())
        if branch.strip() and branch.strip().lower() != "all":
            clauses.append("u.branch = ?")
            params.append(branch.strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.db.fetch_all(
            f"""SELECT u.user_id, u.full_name, u.email, u.department, u.course, u.branch, u.shift_id,
                       COALESCE(s.shift_name, 'General Shift') AS shift_name,
                       u.contact_number, u.date_of_joining, u.is_active,
                       u.face_dataset_path, u.created_at, u.updated_at
                FROM users u LEFT JOIN shifts s ON u.shift_id = s.shift_id {where} ORDER BY u.full_name ASC""",
            tuple(params),
        )

    def list_departments(self) -> list[str]:
        return [str(r["department"]) for r in self.db.fetch_all("SELECT DISTINCT department FROM users WHERE department != '' AND is_active = 1 ORDER BY department ASC")]

    def list_branches(self) -> list[str]:
        return [str(r["branch"]) for r in self.db.fetch_all("SELECT DISTINCT branch FROM users WHERE branch != '' AND is_active = 1 ORDER BY branch ASC")]

    def count_users(self, active_only: bool = True) -> int:
        row = self.db.fetch_one("SELECT COUNT(*) AS cnt FROM users" + (" WHERE is_active = 1" if active_only else ""))
        return int(row["cnt"]) if row else 0

    # Holidays & Leaves
    def add_holiday(self, holiday_date: str, title: str, branch: str = "All Branches") -> int:
        if self.get_holiday_on_date(holiday_date):
            raise DuplicateRecordError(f"A holiday is already configured on {holiday_date}.")
        return self.db.execute_insert("INSERT INTO holidays (holiday_date, title, branch, created_at) VALUES (?, ?, ?, ?)", (holiday_date.strip(), title.strip(), branch.strip() or "All Branches", self._now_ts()))

    def delete_holiday(self, holiday_id: int) -> bool:
        return self.db.execute("DELETE FROM holidays WHERE holiday_id = ?", (int(holiday_id),)) > 0

    def list_holidays(self, month_prefix: str = "") -> list[dict[str, Any]]:
        if month_prefix.strip():
            return self.db.fetch_all("SELECT holiday_id, holiday_date, title, branch, created_at FROM holidays WHERE holiday_date LIKE ? ORDER BY holiday_date ASC", (f"{month_prefix.strip()}%",))
        return self.db.fetch_all("SELECT holiday_id, holiday_date, title, branch, created_at FROM holidays ORDER BY holiday_date ASC")

    def get_holiday_on_date(self, date_str: str) -> dict[str, Any] | None:
        return self.db.fetch_one("SELECT holiday_id, holiday_date, title, branch FROM holidays WHERE holiday_date = ?", (date_str.strip(),))

    def add_leave_request(self, user_id: str, leave_type: str, start_date: str, end_date: str, reason: str = "", status: str = "Pending", approved_by: str = "") -> int:
        now = self._now_ts()
        return self.db.execute_insert(
            "INSERT INTO leave_requests (user_id, leave_type, start_date, end_date, reason, status, approved_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id.strip().upper(), leave_type.strip(), start_date.strip(), end_date.strip(), reason.strip(), status.strip(), approved_by.strip(), now, now),
        )

    def update_leave_status(self, leave_id: int, status: str, approved_by: str) -> bool:
        return self.db.execute("UPDATE leave_requests SET status = ?, approved_by = ?, updated_at = ? WHERE leave_id = ?", (status.strip(), approved_by.strip(), self._now_ts(), int(leave_id))) > 0

    def delete_leave_request(self, leave_id: int) -> bool:
        return self.db.execute("DELETE FROM leave_requests WHERE leave_id = ?", (int(leave_id),)) > 0

    def list_leave_requests(self, status: str = "", search: str = "") -> list[dict[str, Any]]:
        clauses, params = [], []
        if status.strip() and status.strip().lower() != "all":
            clauses.append("l.status = ?")
            params.append(status.strip())
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(l.user_id LIKE ? OR u.full_name LIKE ? OR l.leave_type LIKE ?)")
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.db.fetch_all(
            f"""SELECT l.leave_id, l.user_id, COALESCE(u.full_name, l.user_id) AS full_name,
                       COALESCE(u.department, '') AS department, l.leave_type, l.start_date, l.end_date,
                       l.reason, l.status, l.approved_by, l.created_at
                FROM leave_requests l LEFT JOIN users u ON l.user_id = u.user_id {where} ORDER BY l.leave_id DESC""",
            tuple(params),
        )

    def get_approved_leaves_on_date(self, date_str: str) -> dict[str, dict[str, Any]]:
        rows = self.db.fetch_all("SELECT user_id, leave_type, start_date, end_date, reason FROM leave_requests WHERE status = 'Approved' AND start_date <= ? AND end_date >= ?", (date_str, date_str))
        return {str(r["user_id"]): r for r in rows}

    def get_approved_leave_dates_in_month(self, month_prefix: str) -> dict[str, set[str]]:
        year, month = map(int, month_prefix.split("-"))
        month_start = datetime(year, month, 1).date()
        month_end = (datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)).date() - timedelta(days=1)
        rows = self.db.fetch_all("SELECT user_id, start_date, end_date FROM leave_requests WHERE status = 'Approved' AND start_date <= ? AND end_date >= ?", (month_end.strftime("%Y-%m-%d"), month_start.strftime("%Y-%m-%d")))
        mapping: dict[str, set[str]] = {}
        for r in rows:
            s = max(datetime.strptime(r["start_date"], "%Y-%m-%d").date(), month_start)
            e = min(datetime.strptime(r["end_date"], "%Y-%m-%d").date(), month_end)
            bucket = mapping.setdefault(str(r["user_id"]), set())
            cur = s
            while cur <= e:
                bucket.add(cur.strftime("%Y-%m-%d"))
                cur += timedelta(days=1)
        return mapping

    # Attendance
    def get_attendance_for_user_date(self, user_id: str, date_str: str) -> dict[str, Any] | None:
        return self.db.fetch_one(
            """SELECT attendance_id, user_id, name, branch, shift_name, date, check_in_time,
                      check_out_time, worked_hours, overtime_hours, status, confidence, source, notes
               FROM attendance WHERE user_id = ? AND date = ?""",
            (user_id.strip().upper(), date_str.strip()),
        )

    def mark_attendance(self, user_id: str, name: str, date_str: str, check_in_time: str, status: str = "Present", confidence: float = 0.0, notes: str = "", branch: str = "", shift_name: str = "", check_out_time: str = "", worked_hours: float = 0.0, overtime_hours: float = 0.0, source: str = "Biometric-LBPH") -> int:
        uid = user_id.strip().upper()
        if self.get_attendance_for_user_date(uid, date_str):
            raise DuplicateRecordError(f"Attendance already marked for {name} ({uid}) on {date_str}.")
        return self.db.execute_insert(
            """INSERT INTO attendance (user_id, name, branch, shift_name, date, check_in_time, check_out_time,
                                       worked_hours, overtime_hours, status, confidence, source, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (uid, name.strip(), branch.strip(), shift_name.strip(), date_str.strip(), check_in_time.strip(), check_out_time.strip(), round(float(worked_hours), 2), round(float(overtime_hours), 2), status.strip(), round(float(confidence), 2), source.strip(), notes.strip()),
        )

    def record_checkout(self, attendance_id: int, check_out_time: str, worked_hours: float, overtime_hours: float, status: str, notes: str = "") -> bool:
        return self.db.execute("UPDATE attendance SET check_out_time = ?, worked_hours = ?, overtime_hours = ?, status = ?, notes = ? WHERE attendance_id = ?", (check_out_time.strip(), round(float(worked_hours), 2), round(float(overtime_hours), 2), status.strip(), notes.strip(), int(attendance_id))) > 0

    def update_attendance(self, attendance_id: int, status: str, check_in_time: str, notes: str = "", check_out_time: str | None = None, worked_hours: float | None = None, overtime_hours: float | None = None) -> bool:
        if check_out_time is None:
            return self.db.execute("UPDATE attendance SET status = ?, check_in_time = ?, notes = ? WHERE attendance_id = ?", (status.strip(), check_in_time.strip(), notes.strip(), int(attendance_id))) > 0
        return self.db.execute(
            "UPDATE attendance SET status = ?, check_in_time = ?, check_out_time = ?, worked_hours = ?, overtime_hours = ?, notes = ? WHERE attendance_id = ?",
            (status.strip(), check_in_time.strip(), check_out_time.strip(), round(float(worked_hours or 0.0), 2), round(float(overtime_hours or 0.0), 2), notes.strip(), int(attendance_id)),
        ) > 0

    def delete_attendance(self, attendance_id: int) -> bool:
        return self.db.execute("DELETE FROM attendance WHERE attendance_id = ?", (int(attendance_id),)) > 0

    def list_attendance(self, date_str: str = "", month_prefix: str = "", department: str = "", branch: str = "", search: str = "", status: str = "", limit: int | None = None) -> list[dict[str, Any]]:
        clauses, params = [], []
        if date_str.strip():
            clauses.append("a.date = ?"); params.append(date_str.strip())
        elif month_prefix.strip():
            clauses.append("a.date LIKE ?"); params.append(f"{month_prefix.strip()}%")
        if department.strip() and department.strip().lower() != "all":
            clauses.append("u.department = ?"); params.append(department.strip())
        if branch.strip() and branch.strip().lower() != "all":
            clauses.append("COALESCE(NULLIF(a.branch, ''), u.branch) = ?"); params.append(branch.strip())
        if status.strip() and status.strip().lower() != "all":
            clauses.append("a.status = ?"); params.append(status.strip())
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(a.user_id LIKE ? OR a.name LIKE ?)"); params.extend([like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None and limit > 0 else ""
        return self.db.fetch_all(
            f"""SELECT a.attendance_id, a.user_id, a.name, COALESCE(u.department, '') AS department,
                       COALESCE(u.course, '') AS course, COALESCE(NULLIF(a.branch, ''), u.branch, '') AS branch,
                       COALESCE(a.shift_name, '') AS shift_name, a.date, a.check_in_time,
                       COALESCE(a.check_out_time, '') AS check_out_time, COALESCE(a.worked_hours, 0.0) AS worked_hours,
                       COALESCE(a.overtime_hours, 0.0) AS overtime_hours, a.status, a.confidence,
                       COALESCE(a.source, 'Biometric-LBPH') AS source, a.notes
                FROM attendance a LEFT JOIN users u ON a.user_id = u.user_id {where}
                ORDER BY a.date DESC, a.check_in_time DESC, a.attendance_id DESC {limit_sql}""",
            tuple(params),
        )

    def get_dashboard_stats(self, date_str: str | None = None) -> dict[str, Any]:
        target_date = date_str or datetime.now().strftime("%Y-%m-%d")
        total_users = self.count_users(active_only=True)
        rows = self.db.fetch_all("SELECT user_id, status, check_out_time, worked_hours FROM attendance WHERE date = ?", (target_date,))
        present_set = {r["user_id"] for r in rows if r["status"] in {"Present", "Late", "Half Day"}}
        late_set = {r["user_id"] for r in rows if r["status"] == "Late"}
        currently_in = sum(1 for r in rows if r["status"] in {"Present", "Late", "Half Day"} and not (r.get("check_out_time") or "").strip())
        hrs = [float(r["worked_hours"] or 0.0) for r in rows if float(r["worked_hours"] or 0.0) > 0]
        leaves_today = self.get_approved_leaves_on_date(target_date)
        on_leave = len([uid for uid in leaves_today if uid not in present_set])
        holiday = self.get_holiday_on_date(target_date)
        present_today = len(present_set)
        absent_today = 0 if holiday else max(total_users - present_today - on_leave, 0)
        denom = max(total_users - on_leave, 0)
        pct = 100.0 if (holiday and present_today == 0) else round((present_today / denom * 100.0) if denom > 0 else 0.0, 1)
        return {
            "date": target_date, "total_users": total_users, "present_today": present_today,
            "late_today": len(late_set), "on_leave_today": on_leave, "currently_in": currently_in,
            "absent_today": absent_today, "avg_hours": round(sum(hrs) / len(hrs), 2) if hrs else 0.0,
            "percentage": pct, "holiday_title": holiday["title"] if holiday else "",
        }

    def get_recent_trend(self, days: int = 7) -> list[dict[str, Any]]:
        total_users = self.count_users(active_only=True)
        today = datetime.now().date()
        result = []
        for offset in range(days - 1, -1, -1):
            day = today - timedelta(days=offset)
            day_str = day.strftime("%Y-%m-%d")
            row = self.db.fetch_one(
                "SELECT COUNT(DISTINCT user_id) AS present_cnt, COUNT(DISTINCT CASE WHEN status = 'Late' THEN user_id END) AS late_cnt FROM attendance WHERE date = ? AND status IN ('Present', 'Late', 'Half Day')",
                (day_str,),
            )
            present = int(row["present_cnt"]) if row else 0
            late = int(row["late_cnt"]) if row else 0
            result.append({"date": day_str, "label": day.strftime("%d %b"), "present": present, "late": late, "absent": max(total_users - present, 0), "total": total_users})
        return result

    def get_distinct_attendance_dates_in_month(self, month_prefix: str) -> list[str]:
        return [str(r["date"]) for r in self.db.fetch_all("SELECT DISTINCT date FROM attendance WHERE date LIKE ? ORDER BY date ASC", (f"{month_prefix.strip()}%",))]

    # Settings & Audit
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.db.fetch_one("SELECT setting_value FROM app_settings WHERE setting_key = ?", (key,))
        return str(row["setting_value"]) if row else default

    def get_all_settings(self) -> dict[str, str]:
        return {str(r["setting_key"]): str(r["setting_value"]) for r in self.db.fetch_all("SELECT setting_key, setting_value FROM app_settings")}

    def set_setting(self, key: str, value: str) -> None:
        now = self._now_ts()
        if self.db.fetch_one("SELECT setting_key FROM app_settings WHERE setting_key = ?", (key,)):
            self.db.execute("UPDATE app_settings SET setting_value = ?, updated_at = ? WHERE setting_key = ?", (str(value), now, key))
        else:
            self.db.execute("INSERT INTO app_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)", (key, str(value), now))

    def log_audit(self, admin_username: str, action: str, details: str = "", role: str = "", entity: str = "") -> None:
        self.db.execute("INSERT INTO audit_logs (admin_username, role, action, entity, details, created_at) VALUES (?, ?, ?, ?, ?, ?)", (admin_username.strip(), role.strip(), action.strip(), entity.strip(), details.strip(), self._now_ts()))

    def list_audit_logs(self, limit: int = 80) -> list[dict[str, Any]]:
        return self.db.fetch_all("SELECT log_id, admin_username, COALESCE(role, '') AS role, action, COALESCE(entity, '') AS entity, details, created_at FROM audit_logs ORDER BY log_id DESC LIMIT ?", (int(limit),))
