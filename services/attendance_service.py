"""Enterprise attendance engine: Shifts, Grace Period, Late, Check-In/Out, Hours, Overtime & Audit."""

from __future__ import annotations

import platform
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from database.repository import AttendanceRepository, DuplicateRecordError
from utils.logger import get_logger

logger = get_logger("services.attendance")


@dataclass(frozen=True)
class AttendanceEvent:
    outcome: str
    user_id: str | None
    name: str
    status: str
    message: str
    timestamp: str
    worked_hours: float = 0.0
    overtime_hours: float = 0.0
    confidence_pct: float = 0.0


def play_chime_async(success: bool = True) -> None:
    if platform.system() != "Windows":
        return

    def _beep() -> None:
        try:
            import winsound
            winsound.Beep(920 if success else 420, 110)
        except Exception:
            pass

    threading.Thread(target=_beep, daemon=True).start()


def compute_worked_and_overtime(date_str: str, check_in_str: str, check_out_str: str, full_day_hours: float = 8.0, half_day_hours: float = 4.0, was_late: bool = False) -> tuple[float, float, str]:
    in_dt = datetime.strptime(f"{date_str} {check_in_str}", "%Y-%m-%d %H:%M:%S")
    out_dt = datetime.strptime(f"{date_str} {check_out_str}", "%Y-%m-%d %H:%M:%S")
    if out_dt < in_dt:
        out_dt += timedelta(days=1)
    worked = max(0.0, (out_dt - in_dt).total_seconds() / 3600.0)
    worked_r = round(worked, 2)
    overtime_r = round(max(0.0, worked - full_day_hours), 2)
    if worked < half_day_hours:
        st = "Half Day"
    elif was_late:
        st = "Late"
    else:
        st = "Present"
    return worked_r, overtime_r, st


def classify_checkin_status(now_dt: datetime, shift_start_hm: str, grace_minutes: int) -> str:
    try:
        sh, sm = map(int, shift_start_hm.strip().split(":"))
        cutoff = now_dt.replace(hour=sh, minute=sm, second=0, microsecond=0) + timedelta(minutes=int(grace_minutes))
        if sh >= 18 and now_dt.hour < 6:
            return "Late"
        return "Late" if now_dt > cutoff else "Present"
    except Exception:
        return "Present"


class AttendanceService:
    def __init__(self, repo: AttendanceRepository, confirmation_frames: int = 3, cooldown_sec: float = 6.0, checkout_min_minutes: float = 5.0, sound_enabled: bool = True) -> None:
        self.repo = repo
        self.confirmation_frames = max(1, int(confirmation_frames))
        self.cooldown_sec = max(0.0, float(cooldown_sec))
        self.checkout_min_minutes = max(0.0, float(checkout_min_minutes))
        self.sound_enabled = bool(sound_enabled)
        self._streak_counts: dict[str, int] = {}
        self._last_event_ts: dict[str, float] = {}
        self._last_event_obj: dict[str, AttendanceEvent] = {}

    def reset_session(self) -> None:
        self._streak_counts.clear()
        self._last_event_ts.clear()
        self._last_event_obj.clear()

    def process_recognized_person(self, user_id: str, full_name: str, confidence_pct: float, mode: str = "AUTO", now_override: datetime | None = None) -> AttendanceEvent:
        now = now_override or datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H:%M:%S")
        mono = time.monotonic()

        last_ts = self._last_event_ts.get(user_id, 0.0)
        if last_ts > 0 and (mono - last_ts) < self.cooldown_sec and user_id in self._last_event_obj:
            return self._last_event_obj[user_id]

        streak = self._streak_counts.get(user_id, 0) + 1
        self._streak_counts[user_id] = streak
        if streak < self.confirmation_frames:
            return AttendanceEvent("CONFIRMING", user_id, full_name, "Verifying", f"Verifying {full_name}... ({streak}/{self.confirmation_frames})", time_str, confidence_pct=confidence_pct)
        self._streak_counts[user_id] = 0

        emp = self.repo.get_user(user_id)
        if not emp or not int(emp.get("is_active", 1)):
            return AttendanceEvent("UNKNOWN", user_id, "Unknown / Inactive", "Denied", f"Employee ID '{user_id}' is inactive or not registered.", time_str, confidence_pct=confidence_pct)

        cname = emp["full_name"]
        branch = emp.get("branch", "")
        shift_name = emp.get("shift_name", "General Shift")
        shift_start = emp.get("shift_start", "09:00")
        grace_min = int(emp.get("grace_minutes", 15))
        full_hrs = float(emp.get("full_day_hours", 8.0))
        half_hrs = float(emp.get("half_day_hours", 4.0))

        existing = self.repo.get_attendance_for_user_date(user_id, date_str)
        if not existing:
            if mode == "CHECK_OUT":
                ev = AttendanceEvent("ALREADY_MARKED", user_id, cname, "No Check-In", f"No check-in found for {cname} today.", time_str, confidence_pct=confidence_pct)
                self._cache(user_id, mono, ev)
                return ev
            status = classify_checkin_status(now, shift_start, grace_min)
            try:
                self.repo.mark_attendance(user_id, cname, date_str, time_str, status, confidence_pct, f"Auto Check-In ({shift_name})", branch, shift_name, source="Biometric-LBPH")
                if self.sound_enabled:
                    play_chime_async(True)
                ev = AttendanceEvent("CHECK_IN", user_id, cname, status, f"CHECK-IN ({status}) at {time_str} — {shift_name}", time_str, confidence_pct=confidence_pct)
                self._cache(user_id, mono, ev)
                return ev
            except DuplicateRecordError:
                existing = self.repo.get_attendance_for_user_date(user_id, date_str)

        if existing and not (existing.get("check_out_time") or "").strip():
            in_dt = datetime.strptime(f"{date_str} {existing['check_in_time']}", "%Y-%m-%d %H:%M:%S")
            elapsed_min = (now - in_dt).total_seconds() / 60.0
            if (mode == "CHECK_OUT" or (mode == "AUTO" and elapsed_min >= self.checkout_min_minutes)) and elapsed_min >= 0.0:
                worked, overtime, final_status = compute_worked_and_overtime(date_str, existing["check_in_time"], time_str, full_hrs, half_hrs, existing.get("status") == "Late")
                note = f"{existing.get('notes', '')} | Auto Check-Out ({worked:.2f}h)".strip(" |")
                self.repo.record_checkout(int(existing["attendance_id"]), time_str, worked, overtime, final_status, note)
                if self.sound_enabled:
                    play_chime_async(True)
                ot_txt = f", OT {overtime:.2f}h" if overtime > 0 else ""
                ev = AttendanceEvent("CHECK_OUT", user_id, cname, final_status, f"CHECK-OUT at {time_str} — {worked:.2f}h worked{ot_txt}", time_str, worked, overtime, confidence_pct)
                self._cache(user_id, mono, ev)
                return ev
            ev = AttendanceEvent("ALREADY_MARKED", user_id, cname, existing.get("status", "Present"), f"Already Checked In at {existing['check_in_time']}", existing["check_in_time"], confidence_pct=confidence_pct)
            self._cache(user_id, mono, ev)
            return ev

        w_prev = float(existing.get("worked_hours", 0.0)) if existing else 0.0
        out_prev = existing.get("check_out_time", "") if existing else ""
        ev = AttendanceEvent("ALREADY_MARKED", user_id, cname, existing.get("status", "Present") if existing else "Present", f"Shift Completed (Out {out_prev}, {w_prev:.2f}h)", out_prev or time_str, w_prev, confidence_pct=confidence_pct)
        self._cache(user_id, mono, ev)
        return ev

    def _cache(self, uid: str, mono: float, ev: AttendanceEvent) -> None:
        self._last_event_ts[uid] = mono
        self._last_event_obj[uid] = ev

    def admin_edit_attendance(self, admin_username: str, attendance_id: int, status: str, check_in_time: str, notes: str, check_out_time: str | None = None, role: str = "", date_str: str = "") -> bool:
        worked = overtime = None
        if check_out_time is not None and check_out_time.strip() and date_str:
            try:
                worked, overtime, _ = compute_worked_and_overtime(date_str, check_in_time, check_out_time)
            except Exception:
                worked, overtime = 0.0, 0.0
        ok = self.repo.update_attendance(attendance_id, status, check_in_time, notes, check_out_time, worked, overtime)
        if ok:
            self.repo.log_audit(admin_username, "REGULARIZE_ATTENDANCE", f"id={attendance_id}, status={status}, in={check_in_time}, out={check_out_time or '—'}", role=role, entity="attendance")
        return ok

    def admin_add_manual_attendance(self, admin_username: str, user_id: str, date_str: str, check_in_time: str, status: str = "Present", notes: str = "HR Regularization", check_out_time: str = "", role: str = "") -> int:
        emp = self.repo.get_user(user_id)
        if not emp:
            raise ValueError(f"Employee ID '{user_id}' not found.")
        worked = overtime = 0.0
        if check_out_time.strip():
            worked, overtime, _ = compute_worked_and_overtime(date_str, check_in_time, check_out_time, float(emp.get("full_day_hours", 8.0)), float(emp.get("half_day_hours", 4.0)), status == "Late")
        rid = self.repo.mark_attendance(user_id, emp["full_name"], date_str, check_in_time, status, 100.0, notes, emp.get("branch", ""), emp.get("shift_name", ""), check_out_time.strip(), worked, overtime, "HR-Manual")
        self.repo.log_audit(admin_username, "MANUAL_ATTENDANCE", f"emp={user_id}, date={date_str}, status={status}", role=role, entity="attendance")
        return rid

    def admin_delete_attendance(self, admin_username: str, attendance_id: int, role: str = "") -> bool:
        ok = self.repo.delete_attendance(attendance_id)
        if ok:
            self.repo.log_audit(admin_username, "DELETE_ATTENDANCE", f"Deleted id={attendance_id}", role=role, entity="attendance")
        return ok
