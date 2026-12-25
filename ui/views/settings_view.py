"""Enterprise Settings, RBAC Admin Provisioning, Backup & Audit Log view."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from config.settings import BACKUPS_DIR, ROLES, has_permission
from database.connection import DatabaseManager
from database.repository import AttendanceRepository
from services.auth_service import AuthService
from services.camera_manager import CameraManager
from ui.theme import COLORS, font, make_button, make_card, make_labeled_entry, make_page_header, make_scrollable_treeview


class SettingsView(tk.Frame):
    def __init__(self, parent: tk.Widget, db: DatabaseManager, repo: AttendanceRepository, auth_service: AuthService, on_logout: Callable[[], None], admin_username: str = "admin", admin_role: str = "SUPER_ADMIN") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.db = db; self.repo = repo; self.auth_service = auth_service; self.on_logout = on_logout
        self.admin_username = admin_username; self.admin_role = admin_role
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Enterprise Settings, RBAC & Audit", "Biometric policy, camera diagnostics, admin accounts, backups & audit trail.")
        make_button(header.actions, "⏻  Sign Out", command=self._logout, variant="danger", pady=7, padx=16).pack(side="left")  # type: ignore[attr-defined]

        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        t_sys, t_sec, t_aud = tk.Frame(nb, bg=COLORS["bg"]), tk.Frame(nb, bg=COLORS["bg"]), tk.Frame(nb, bg=COLORS["bg"])
        nb.add(t_sys, text="  System & Camera  "); nb.add(t_sec, text="  Security & RBAC  "); nb.add(t_aud, text="  Audit Log  ")

        g1 = tk.Frame(t_sys, bg=COLORS["bg"]); g1.pack(fill="both", expand=True, padx=6, pady=12); g1.grid_columnconfigure(0, weight=3); g1.grid_columnconfigure(1, weight=2)
        cfg = make_card(g1, padx=18, pady=14); cfg.grid(row=0, column=0, sticky="nsew", padx=(0, 10)); cb = cfg.body  # type: ignore[attr-defined]
        self.comp_var = tk.StringVar(); self.cam_var = tk.StringVar(); self.thresh_var = tk.StringVar()
        self.samples_var = tk.StringVar(); self.confirm_var = tk.StringVar(); self.gap_var = tk.StringVar()
        self.eye_var = tk.BooleanVar(value=False); self.live_var = tk.BooleanVar(value=False); self.sound_var = tk.BooleanVar(value=True)
        make_labeled_entry(cb, "Company Name", self.comp_var)
        r1 = tk.Frame(cb, bg=COLORS["card"]); r1.pack(fill="x")
        for v, l in [(self.cam_var, "Camera Index (0/1/2)"), (self.thresh_var, "LBPH Threshold (20–120)")]:
            f = tk.Frame(r1, bg=COLORS["card"]); f.pack(side="left", fill="x", expand=True, padx=4); make_labeled_entry(f, l, v)
        r2 = tk.Frame(cb, bg=COLORS["card"]); r2.pack(fill="x")
        for v, l in [(self.samples_var, "Samples/Emp"), (self.confirm_var, "Confirm Frames"), (self.gap_var, "Min Out Gap(m)")]:
            f = tk.Frame(r2, bg=COLORS["card"]); f.pack(side="left", fill="x", expand=True, padx=4); make_labeled_entry(f, l, v)
        tk.Checkbutton(cb, text="Require eye check (OFF recommended for laptop webcams)", variable=self.eye_var, bg=COLORS["card"], font=font(9)).pack(anchor="w")
        tk.Checkbutton(cb, text="Enable gentle micro-motion liveness check in kiosk", variable=self.live_var, bg=COLORS["card"], font=font(9)).pack(anchor="w")
        tk.Checkbutton(cb, text="Play audio chime on Check-In / Check-Out", variable=self.sound_var, bg=COLORS["card"], font=font(9)).pack(anchor="w", pady=(0, 10))
        br = tk.Frame(cb, bg=COLORS["card"]); br.pack(fill="x")
        make_button(br, "Save Settings", command=self._save, variant="primary").pack(side="left", fill="x", expand=True, padx=(0, 6))
        make_button(br, "Detect Cameras", command=self._detect, variant="secondary").pack(side="left", fill="x", expand=True, padx=(6, 0))

        dbc = make_card(g1, padx=18, pady=14); dbc.grid(row=0, column=1, sticky="nsew", padx=(10, 0)); dbb = dbc.body  # type: ignore[attr-defined]
        self.db_info_var = tk.StringVar()
        tk.Label(dbb, text="Database & Backup", bg=COLORS["card"], font=font(12, "bold")).pack(anchor="w", pady=(0, 8))
        tk.Label(dbb, textvariable=self.db_info_var, bg="#F8FAFC", justify="left", anchor="w", padx=10, pady=10, wraplength=320, highlightbackground=COLORS["border"], highlightthickness=1).pack(fill="x", pady=(0, 12))
        bb = make_button(dbb, "Create Snapshot Backup", command=self._backup, variant="success"); bb.pack(fill="x")
        if not has_permission(self.admin_role, "backup_db"): bb.configure(state="disabled")

        g2 = tk.Frame(t_sec, bg=COLORS["bg"]); g2.pack(fill="both", expand=True, padx=6, pady=12); g2.grid_columnconfigure(0, weight=2); g2.grid_columnconfigure(1, weight=3); g2.grid_rowconfigure(0, weight=1)
        pwc = make_card(g2, padx=16, pady=14); pwc.grid(row=0, column=0, sticky="nsew", padx=(0, 10)); pb = pwc.body  # type: ignore[attr-defined]
        tk.Label(pb, text="Change Password", bg=COLORS["card"], font=font(12, "bold")).pack(anchor="w", pady=(0, 8))
        self.opw = tk.StringVar(); self.npw = tk.StringVar(); self.cpw = tk.StringVar()
        make_labeled_entry(pb, "Current Password", self.opw, show="•")
        make_labeled_entry(pb, "New Password (8+ chars, Aa1@)", self.npw, show="•")
        make_labeled_entry(pb, "Confirm Password", self.cpw, show="•")
        make_button(pb, "Update Password", command=self._change_pw, variant="dark").pack(fill="x", pady=(6, 0))

        ac = make_card(g2, padx=16, pady=14); ac.grid(row=0, column=1, sticky="nsew", padx=(10, 0)); ab = ac.body  # type: ignore[attr-defined]
        tk.Label(ab, text="RBAC Admin Accounts", bg=COLORS["card"], font=font(12, "bold")).pack(anchor="w", pady=(0, 6))
        tw, self.adm_tree = make_scrollable_treeview(ab, [("u", "Username", 95, "center"), ("n", "Name", 135, "w"), ("r", "Role", 100, "center"), ("s", "Status", 65, "center"), ("l", "Last Login", 130, "center")], height=7); tw.pack(fill="both", expand=True, pady=(0, 8))
        if has_permission(self.admin_role, "manage_admins"):
            self.nu = tk.StringVar(); self.nn = tk.StringVar(); self.nr = tk.StringVar(value="HR_ADMIN"); self.np = tk.StringVar()
            ra = tk.Frame(ab, bg=COLORS["card"]); ra.pack(fill="x")
            for v, l in [(self.nu, "Username"), (self.nn, "Full Name"), (self.np, "Temp Password")]:
                f = tk.Frame(ra, bg=COLORS["card"]); f.pack(side="left", fill="x", expand=True, padx=3); make_labeled_entry(f, l, v, show="•" if v is self.np else "")
            rb2 = tk.Frame(ab, bg=COLORS["card"]); rb2.pack(fill="x", pady=(4, 0))
            ttk.Combobox(rb2, textvariable=self.nr, values=ROLES, state="readonly", width=16).pack(side="left", padx=(0, 8))
            make_button(rb2, "＋ Create Admin", command=self._create_admin, variant="primary", pady=6).pack(side="left")

        ac2 = make_card(t_aud, padx=14, pady=12); ac2.pack(fill="both", expand=True, padx=6, pady=12)
        make_button(ac2.body, "↻ Refresh Log", command=self.refresh, variant="secondary", pady=4).pack(anchor="e", pady=(0, 6))  # type: ignore[attr-defined]
        twa, self.aud_tree = make_scrollable_treeview(ac2.body, [("t", "Timestamp", 140, "center"), ("u", "User", 90, "center"), ("r", "Role", 100, "center"), ("a", "Action", 155, "center"), ("e", "Entity", 90, "center"), ("d", "Details", 360, "w")], height=16); twa.pack(fill="both", expand=True)  # type: ignore[attr-defined]

    def refresh(self) -> None:
        s = self.repo.get_all_settings()
        self.comp_var.set(s.get("institution_name", "GlobalTech Solutions Pvt. Ltd."))
        self.cam_var.set(s.get("camera_index", "0")); self.thresh_var.set(s.get("lbph_threshold", "68.0"))
        self.samples_var.set(s.get("samples_per_user", "40")); self.confirm_var.set(s.get("confirmation_frames", "3")); self.gap_var.set(s.get("checkout_min_minutes", "5"))
        self.eye_var.set(s.get("require_eye_check", "0") == "1"); self.live_var.set(s.get("liveness_check", "0") == "1"); self.sound_var.set(s.get("sound_enabled", "1") == "1")
        ok, msg = self.db.test_connection()
        self.db_info_var.set(f"{msg}\nEngine: {self.db.backend.upper()}\nPath: {self.db.sqlite_path}" if ok else msg)
        for i in self.adm_tree.get_children(): self.adm_tree.delete(i)
        for a in self.repo.list_admins(): self.adm_tree.insert("", "end", values=(a["username"], a["full_name"], a["role"], "Active" if int(a["is_active"]) else "Disabled", a.get("last_login") or "Never"))
        for i in self.aud_tree.get_children(): self.aud_tree.delete(i)
        for r in self.repo.list_audit_logs(80): self.aud_tree.insert("", "end", values=(r["created_at"], r["admin_username"], r.get("role", ""), r["action"], r.get("entity", ""), r["details"]))

    def _save(self) -> None:
        try:
            self.repo.set_setting("institution_name", self.comp_var.get().strip() or "GlobalTech Solutions Pvt. Ltd.")
            self.repo.set_setting("camera_index", str(max(0, int(self.cam_var.get()))))
            self.repo.set_setting("lbph_threshold", f"{float(self.thresh_var.get()):.1f}")
            self.repo.set_setting("samples_per_user", str(max(10, int(self.samples_var.get()))))
            self.repo.set_setting("confirmation_frames", str(max(1, int(self.confirm_var.get()))))
            self.repo.set_setting("checkout_min_minutes", f"{max(0.0, float(self.gap_var.get())):.1f}")
            self.repo.set_setting("require_eye_check", "1" if self.eye_var.get() else "0")
            self.repo.set_setting("liveness_check", "1" if self.live_var.get() else "0")
            self.repo.set_setting("sound_enabled", "1" if self.sound_var.get() else "0")
            messagebox.showinfo("Saved", "Settings saved.", parent=self)
        except ValueError:
            messagebox.showwarning("Invalid", "Numeric fields must be valid numbers.", parent=self)

    def _detect(self) -> None:
        cams = CameraManager.probe_available_cameras(3)
        messagebox.showinfo("Cameras", f"Available camera indices: {', '.join(map(str, cams))}" if cams else "No camera found. Check privacy settings & close Zoom/Teams.", parent=self)

    def _change_pw(self) -> None:
        if self.npw.get() != self.cpw.get(): messagebox.showwarning("Mismatch", "Passwords do not match.", parent=self); return
        ok, msg = self.auth_service.change_password(self.admin_username, self.opw.get(), self.npw.get())
        (messagebox.showinfo if ok else messagebox.showerror)("Password", msg, parent=self)
        if ok: self.opw.set(""); self.npw.set(""); self.cpw.set("")

    def _create_admin(self) -> None:
        ok, msg = self.auth_service.create_admin_account(self.admin_username, self.admin_role, self.nu.get(), self.nn.get(), "", self.nr.get(), self.np.get())
        (messagebox.showinfo if ok else messagebox.showerror)("Admin", msg, parent=self)
        if ok: self.nu.set(""); self.nn.set(""); self.np.set(""); self.refresh()

    def _backup(self) -> None:
        try: bp = self.db.backup_sqlite(BACKUPS_DIR); messagebox.showinfo("Backup", f"Saved to:\n{bp}", parent=self)
        except Exception as exc: messagebox.showerror("Backup Failed", str(exc), parent=self)

    def _logout(self) -> None:
        if messagebox.askyesno("Sign Out", "Sign out now?", parent=self): self.on_logout()
