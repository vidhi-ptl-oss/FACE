"""Main MNC Enterprise window controller with RBAC sidebar navigation."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from config.settings import APP_NAME, APP_SHORT_NAME, APP_VERSION, has_permission
from database.connection import DatabaseManager
from database.repository import AttendanceRepository
from services.attendance_service import AttendanceService
from services.auth_service import AuthService
from services.dataset_service import DatasetService
from services.model_trainer import ModelTrainer
from services.recognizer_service import FaceRecognizerService
from services.report_service import ReportService
from ui.theme import COLORS, configure_ttk_styles, font
from ui.views.capture_view import CaptureView
from ui.views.dashboard_view import DashboardView
from ui.views.leaves_view import LeavesView
from ui.views.login_view import LoginView
from ui.views.recognition_view import RecognitionView
from ui.views.records_view import RecordsView
from ui.views.registration_view import RegistrationView
from ui.views.reports_view import ReportsView
from ui.views.settings_view import SettingsView
from ui.views.shifts_view import ShiftsView
from ui.views.training_view import TrainingView

NAV_ITEMS: list[tuple[str, str, str, str]] = [
    ("dashboard", "Executive Dashboard", "⌂", "dashboard"),
    ("registration", "Employees", "👥", "employees"),
    ("capture", "Biometric Capture", "📷", "capture"),
    ("training", "Model Training", "⚡", "training"),
    ("recognition", "Attendance Kiosk", "◉", "kiosk"),
    ("records", "Attendance Logs", "☰", "records"),
    ("leaves", "Leaves & WFH", "◫", "leaves"),
    ("shifts", "Shifts & Holidays", "◷", "shifts"),
    ("reports", "Payroll Reports", "▤", "reports"),
    ("settings", "Settings & RBAC", "⚙", "settings"),
]


class AttendanceApp:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db; self.repo = AttendanceRepository(db); self.auth_service = AuthService(self.repo)
        self.dataset_service = DatasetService(); self.trainer = ModelTrainer(self.repo)
        self.recognizer = FaceRecognizerService(); self.attendance_service = AttendanceService(self.repo); self.report_service = ReportService(self.repo)
        self.root = tk.Tk(); self.root.title(APP_NAME); self.root.geometry("1320x780"); self.root.minsize(1100, 680); self.root.configure(bg=COLORS["bg"])
        configure_ttk_styles(self.root)
        self._current_admin: dict[str, Any] | None = None; self._shell: tk.Frame | None = None; self._login_view: LoginView | None = None
        self._views: dict[str, tk.Frame] = {}; self._nav_buttons: dict[str, tk.Button] = {}; self._active_key = ""
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._show_login()

    def _show_login(self) -> None:
        self._cleanup_views()
        if self._shell is not None: self._shell.destroy(); self._shell = None
        self._login_view = LoginView(self.root, self.auth_service, self._on_login_success, self.repo.get_setting("institution_name", "GlobalTech Solutions Pvt. Ltd."))
        self._login_view.pack(fill="both", expand=True)

    def _on_login_success(self, admin: dict[str, Any]) -> None:
        self._current_admin = admin
        if self._login_view is not None: self._login_view.destroy(); self._login_view = None
        self._build_shell(admin["username"], admin.get("role", "HR_ADMIN"))
        self.navigate("dashboard")

    def _build_shell(self, admin_username: str, admin_role: str) -> None:
        self._shell = tk.Frame(self.root, bg=COLORS["bg"]); self._shell.pack(fill="both", expand=True)
        sidebar = tk.Frame(self._shell, bg=COLORS["sidebar_bg"], width=238); sidebar.pack(side="left", fill="y"); sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=COLORS["sidebar_bg"]); brand.pack(fill="x", padx=18, pady=(20, 14))
        tk.Label(brand, text=APP_SHORT_NAME, bg=COLORS["sidebar_bg"], fg="#FFFFFF", font=font(12, "bold")).pack(anchor="w")
        tk.Label(brand, text="Workforce Suite • MNC", bg=COLORS["sidebar_bg"], fg="#93C5FD", font=font(9)).pack(anchor="w")
        tk.Frame(sidebar, bg="#1E293B", height=1).pack(fill="x", padx=16, pady=(0, 8))

        self._nav_buttons.clear()
        for key, label, icon, perm in NAV_ITEMS:
            if not has_permission(admin_role, perm): continue
            btn = tk.Button(sidebar, text=f"  {icon}   {label}", anchor="w", bg=COLORS["sidebar_bg"], fg=COLORS["sidebar_text"], activebackground=COLORS["sidebar_hover"], activeforeground="#FFFFFF", relief="flat", bd=0, font=font(9, "bold"), padx=14, pady=9, cursor="hand2", command=lambda k=key: self.navigate(k))
            btn.pack(fill="x", padx=10, pady=2); self._nav_buttons[key] = btn

        footer = tk.Frame(sidebar, bg="#1E293B"); footer.pack(side="bottom", fill="x", padx=12, pady=12)
        tk.Label(footer, text=admin_username, bg="#1E293B", fg="#F8FAFC", font=font(9, "bold")).pack(anchor="w", padx=10, pady=(7, 1))
        tk.Label(footer, text=f"{admin_role} • v{APP_VERSION}", bg="#1E293B", fg="#93C5FD", font=font(8)).pack(anchor="w", padx=10, pady=(0, 7))

        host = tk.Frame(self._shell, bg=COLORS["bg"]); host.pack(side="right", fill="both", expand=True)
        self._views = {
            "dashboard": DashboardView(host, self.repo, self.navigate, admin_username, admin_role),
            "registration": RegistrationView(host, self.repo, self.dataset_service, self._open_capture_for_user, admin_username, admin_role),
            "capture": CaptureView(host, self.repo, self.dataset_service, lambda: self.navigate("training")),
            "training": TrainingView(host, self.repo, self.dataset_service, self.trainer, lambda: self.navigate("recognition"), admin_username),
            "recognition": RecognitionView(host, self.repo, self.recognizer, self.attendance_service),
            "records": RecordsView(host, self.repo, self.attendance_service, self.auth_service, admin_username, admin_role),
            "leaves": LeavesView(host, self.repo, admin_username, admin_role),
            "shifts": ShiftsView(host, self.repo, admin_username, admin_role),
            "reports": ReportsView(host, self.repo, self.report_service),
            "settings": SettingsView(host, self.db, self.repo, self.auth_service, self._logout, admin_username, admin_role),
        }

    def navigate(self, key: str) -> None:
        if key not in self._views: return
        if self._active_key in self._views:
            prev = self._views[self._active_key]
            if hasattr(prev, "on_hide"): prev.on_hide()  # type: ignore[attr-defined]
            prev.pack_forget()
        self._active_key = key
        for bk, btn in self._nav_buttons.items():
            btn.configure(bg=COLORS["sidebar_active"] if bk == key else COLORS["sidebar_bg"], fg=COLORS["sidebar_text_active"] if bk == key else COLORS["sidebar_text"])
        v = self._views[key]; v.pack(fill="both", expand=True)
        if hasattr(v, "refresh") and key != "capture": v.refresh()  # type: ignore[attr-defined]

    def _open_capture_for_user(self, uid: str) -> None:
        if "capture" not in self._nav_buttons: return
        self.navigate("capture")
        cap = self._views.get("capture")
        if isinstance(cap, CaptureView): cap.refresh(preselect_user_id=uid)

    def _cleanup_views(self) -> None:
        for v in self._views.values():
            if hasattr(v, "on_hide"):
                try: v.on_hide()  # type: ignore[attr-defined]
                except Exception: pass
        self._views.clear(); self._active_key = ""

    def _logout(self) -> None:
        if self._current_admin: self.repo.log_audit(self._current_admin["username"], "LOGOUT", "Signed out.", role=self._current_admin.get("role", ""), entity="auth")
        self._current_admin = None; self._show_login()

    def _on_close(self) -> None:
        self._cleanup_views(); self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
