"""Automated test suite for VisionAttend Enterprise v2.1 (including laptop quality fixes)."""

from __future__ import annotations

import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2
import numpy as np
import pytest

from database.connection import DatabaseManager
from database.repository import AttendanceRepository, DuplicateRecordError
from database.schema import initialize_database
from services.attendance_service import AttendanceService, compute_worked_and_overtime
from services.auth_service import AuthService, hash_password, verify_password
from services.dataset_service import DatasetService
from services.face_detector import FaceDetector
from services.model_trainer import ModelTrainer
from services.recognizer_service import FaceRecognizerService
from services.report_service import ReportService


@pytest.fixture()
def env_ctx():
    tmp_dir = Path(tempfile.mkdtemp(prefix="va_v21_test_"))
    db = DatabaseManager(backend="sqlite", sqlite_path=tmp_dir / "enterprise.db")
    initialize_database(db)
    repo = AttendanceRepository(db)
    yield {
        "tmp": tmp_dir,
        "db": db,
        "repo": repo,
        "auth": AuthService(repo),
        "dataset": DatasetService(base_dir=tmp_dir / "dataset"),
        "reports": ReportService(repo, output_dir=tmp_dir / "reports"),
    }
    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_rbac_password_policy_and_lockout(env_ctx):
    auth: AuthService = env_ctx["auth"]
    assert verify_password("CorpPass@2026", hash_password("CorpPass@2026"))
    ok, _, admin = auth.authenticate("admin", "Admin@1234")
    assert ok and admin is not None and admin["role"] == "SUPER_ADMIN"
    assert not auth.change_password("admin", "Admin@1234", "weak")[0]
    assert auth.create_admin_account("admin", "SUPER_ADMIN", "hr_lead", "Priya HR", "p@c.com", "HR_ADMIN", "HrPass@2026")[0]
    assert not auth.create_admin_account("hr_lead", "HR_ADMIN", "m1", "Mgr", "m@c.com", "MANAGER", "MgrPass@2026")[0]
    for _ in range(5):
        ok_f, msg_f, _ = auth.authenticate("hr_lead", "Wrong@123")
        assert not ok_f
    assert "locked" in msg_f.lower()
    assert not auth.authenticate("hr_lead", "HrPass@2026")[0]


def test_shifts_checkout_hours_and_overtime(env_ctx):
    repo: AttendanceRepository = env_ctx["repo"]
    shift = repo.get_shift_by_name("General Shift")
    repo.add_user("EMP1001", "Aarav Mehta", "Engineering", "Senior Engineer", "9876543210", shift_id=int(shift["shift_id"]))
    svc = AttendanceService(repo, confirmation_frames=2, cooldown_sec=0.0, checkout_min_minutes=5.0, sound_enabled=False)

    dt_in = datetime(2026, 12, 24, 9, 30, 0)
    assert svc.process_recognized_person("EMP1001", "Aarav Mehta", 88.0, now_override=dt_in).outcome == "CONFIRMING"
    ev_in = svc.process_recognized_person("EMP1001", "Aarav Mehta", 88.0, now_override=dt_in)
    assert ev_in.outcome == "CHECK_IN" and ev_in.status == "Late"

    dt_out = datetime(2026, 12, 24, 19, 0, 0)
    svc.process_recognized_person("EMP1001", "Aarav Mehta", 90.0, now_override=dt_out)
    ev_out = svc.process_recognized_person("EMP1001", "Aarav Mehta", 90.0, now_override=dt_out)
    assert ev_out.outcome == "CHECK_OUT" and ev_out.worked_hours == 9.5 and ev_out.overtime_hours == 1.5

    wn, otn, stn = compute_worked_and_overtime("2026-12-24", "22:00:00", "06:30:00", full_day_hours=7.5)
    assert wn == 8.5 and otn == 1.0 and stn == "Present"


def test_laptop_friendly_quality_thresholds():
    det = FaceDetector()
    # Mildly soft synthetic 200x200 grayscale image (typical laptop webcam indoors)
    img = np.full((200, 200), 115, dtype=np.uint8)
    cv2.circle(img, (100, 100), 60, 75, 3)
    cv2.GaussianBlur(img, (3, 3), 0.8, dst=img)
    rep_relaxed = det.assess_quality(img, require_eyes=False, strict=False)
    assert rep_relaxed.brightness == pytest.approx(113.0, abs=10.0)
    # Very dark image still flagged
    dark = np.full((200, 200), 10, dtype=np.uint8)
    assert not det.assess_quality(dark, require_eyes=False, strict=False).is_acceptable


def test_leaves_holidays_and_payroll_exports(env_ctx):
    repo: AttendanceRepository = env_ctx["repo"]
    reports: ReportService = env_ctx["reports"]
    repo.add_user("EMP01", "Neha Shah", "Engineering", "Lead", branch="Bengaluru Tech Park")
    repo.add_user("EMP02", "Rohan Verma", "Engineering", "QA", branch="Ahmedabad HQ")
    repo.add_user("EMP03", "Kiran Joshi", "Finance & Accounts", "Analyst", branch="Mumbai Corporate")
    repo.add_holiday("2026-12-25", "Christmas Day", "All Branches")
    with pytest.raises(DuplicateRecordError):
        repo.add_holiday("2026-12-25", "Duplicate")

    repo.mark_attendance("EMP01", "Neha Shah", "2026-12-24", "09:05:00", "Present", 89.0, "Auto", "Bengaluru Tech Park", "General Shift", "18:05:00", 9.0, 1.0)
    lid = repo.add_leave_request("EMP02", "Casual Leave", "2026-12-24", "2026-12-24", "Personal", "Pending")
    assert repo.update_leave_status(lid, "Approved", "admin")

    _, d_sum = reports.build_daily_report("2026-12-24")
    assert d_sum["present"] == 1 and d_sum["on_leave"] == 1 and d_sum["absent"] == 1 and d_sum["percentage"] == 50.0
    _, h_sum = reports.build_daily_report("2026-12-25")
    assert h_sum["absent"] == 0 and h_sum["percentage"] == 100.0

    m_df, m_sum = reports.build_monthly_report("2026-12")
    assert reports.export_csv(m_df, prefix="payroll", period="2026-12").exists()
    assert reports.export_excel(m_df, m_sum, prefix="payroll").exists()
    assert reports.export_pdf(m_df, m_sum, prefix="payroll").exists()


def test_lbph_training_and_prediction(env_ctx):
    tmp: Path = env_ctx["tmp"]; repo: AttendanceRepository = env_ctx["repo"]; ds: DatasetService = env_ctx["dataset"]
    rng = np.random.default_rng(7)
    for uid, name, base in [("EMP901", "Alice", 55), ("EMP902", "Bob", 185)]:
        folder = ds.get_user_dir(uid, create=True)
        repo.add_user(uid, name, "AI & Data Science", "Scientist", "", str(folder))
        for i in range(1, 11):
            img = np.clip(rng.normal(base, 14, (200, 200)), 0, 255).astype(np.uint8)
            cv2.circle(img, (100, 100), 42 if uid == "EMP901" else 68, 255 - base, 4)
            ds.save_face_sample(uid, img, i)

    res = ModelTrainer(repo, ds.base_dir, tmp / "lbph.yml", tmp / "labels.json", tmp / "meta.json").train()
    assert res.success and res.users_trained == 2 and res.images_trained == 20
    rec = FaceRecognizerService(tmp / "lbph.yml", tmp / "labels.json", 80.0)
    assert rec.load_model()[0] and rec.is_loaded
