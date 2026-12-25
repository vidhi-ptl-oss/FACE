"""Enterprise Attendance Logs & HR Regularization view."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from config.settings import has_permission
from database.repository import AttendanceRepository, DuplicateRecordError
from services.attendance_service import AttendanceService
from services.auth_service import AuthService
from ui.theme import COLORS, font, make_button, make_card, make_entry, make_page_header, make_scrollable_treeview, prompt_admin_password
from utils.validators import validate_date, validate_time_hms


class RecordsView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, attendance_service: AttendanceService, auth_service: AuthService, admin_username: str = "admin", admin_role: str = "SUPER_ADMIN") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.attendance_service = attendance_service; self.auth_service = auth_service
        self.admin_username = admin_username; self.admin_role = admin_role
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Attendance Logs & Regularization", "Search daily/monthly Check-In/Out logs, hours & overtime.")
        can_reg = has_permission(self.admin_role, "regularize_attendance")
        for text, cmd, var in [("＋ Manual Entry", self._open_manual_dialog, "primary"), ("Regularize", self._open_edit_dialog, "warning"), ("Delete", self._delete_selected, "danger")]:
            b = make_button(header.actions, text, command=cmd, variant=var, pady=7, padx=12); b.pack(side="left", padx=(6, 0))  # type: ignore[attr-defined]
            if not can_reg: b.configure(state="disabled")

        fcard = make_card(self, padx=14, pady=10); fcard.pack(fill="x", padx=24, pady=(0, 12))
        fb = fcard.body  # type: ignore[attr-defined]
        self.mode_var = tk.StringVar(value="Daily")
        mc = ttk.Combobox(fb, textvariable=self.mode_var, values=["Daily", "Monthly", "All"], state="readonly", width=8, style="Modern.TCombobox"); mc.pack(side="left", padx=(0, 8))
        mc.bind("<<ComboboxSelected>>", lambda _e: self._on_mode_change())
        self.period_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        self.period_entry = make_entry(fb, textvariable=self.period_var, width=12); self.period_entry.pack(side="left", ipady=5, padx=(0, 8))
        self.branch_var = tk.StringVar(value="All")
        self.branch_combo = ttk.Combobox(fb, textvariable=self.branch_var, values=["All"], state="readonly", width=15, style="Modern.TCombobox"); self.branch_combo.pack(side="left", padx=(0, 8))
        self.dept_var = tk.StringVar(value="All")
        self.dept_combo = ttk.Combobox(fb, textvariable=self.dept_var, values=["All"], state="readonly", width=14, style="Modern.TCombobox"); self.dept_combo.pack(side="left", padx=(0, 8))
        self.search_var = tk.StringVar()
        se = make_entry(fb, textvariable=self.search_var, width=16); se.pack(side="left", ipady=5, padx=(0, 8)); se.bind("<Return>", lambda _e: self._load_records())
        make_button(fb, "Apply", command=self._load_records, variant="dark", pady=6, padx=12).pack(side="left", padx=(0, 6))
        make_button(fb, "Today", command=self._reset_today, variant="secondary", pady=6, padx=10).pack(side="left")

        tcard = make_card(self, padx=14, pady=12); tcard.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        self.summary_var = tk.StringVar(value="0 record(s)")
        tk.Label(tcard.body, textvariable=self.summary_var, bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 6))  # type: ignore[attr-defined]
        cols = [("id", "ID", 45, "center"), ("user_id", "Emp ID", 90, "center"), ("name", "Employee Name", 150, "w"), ("branch", "Branch", 115, "w"), ("shift", "Shift", 100, "center"), ("date", "Date", 90, "center"), ("in", "Check-In", 78, "center"), ("out", "Check-Out", 78, "center"), ("hrs", "Hours", 58, "center"), ("ot", "OT", 50, "center"), ("status", "Status", 78, "center"), ("source", "Source", 98, "center")]
        tw, self.tree = make_scrollable_treeview(tcard.body, cols, height=16); tw.pack(fill="both", expand=True)  # type: ignore[attr-defined]

    def refresh(self) -> None:
        self.dept_combo.configure(values=["All"] + self.repo.list_departments())
        self.branch_combo.configure(values=["All"] + self.repo.list_branches())
        self._load_records()

    def _on_mode_change(self) -> None:
        m = self.mode_var.get()
        if m == "Daily": self.period_var.set(datetime.now().strftime("%Y-%m-%d")); self.period_entry.configure(state="normal")
        elif m == "Monthly": self.period_var.set(datetime.now().strftime("%Y-%m")); self.period_entry.configure(state="normal")
        else: self.period_var.set("All Dates"); self.period_entry.configure(state="disabled")
        self._load_records()

    def _reset_today(self) -> None:
        self.mode_var.set("Daily"); self.period_var.set(datetime.now().strftime("%Y-%m-%d")); self.period_entry.configure(state="normal")
        self.branch_var.set("All"); self.dept_var.set("All"); self.search_var.set(""); self._load_records()

    def _load_records(self) -> None:
        m, p = self.mode_var.get(), self.period_var.get().strip()
        date_str = month_prefix = ""
        if m == "Daily":
            ok, msg = validate_date(p)
            if not ok: messagebox.showwarning("Invalid Date", msg, parent=self); return
            date_str = p
        elif m == "Monthly":
            if len(p) != 7 or p[4] != "-": messagebox.showwarning("Invalid Month", "Use YYYY-MM.", parent=self); return
            month_prefix = p
        rows = self.repo.list_attendance(date_str=date_str, month_prefix=month_prefix, department=self.dept_var.get(), branch=self.branch_var.get(), search=self.search_var.get())
        for i in self.tree.get_children(): self.tree.delete(i)
        tot_ot = 0.0
        for r in rows:
            st = r["status"]; tot_ot += float(r.get("overtime_hours", 0.0) or 0.0)
            self.tree.insert("", "end", iid=str(r["attendance_id"]), values=(r["attendance_id"], r["user_id"], r["name"], r.get("branch", ""), r.get("shift_name", ""), r["date"], r["check_in_time"], r.get("check_out_time") or "—", f"{float(r.get('worked_hours', 0.0)):.2f}", f"{float(r.get('overtime_hours', 0.0)):.2f}", st, r.get("source", "")), tags=(st if st in {"Present", "Late", "Absent"} else "even",))
        self.summary_var.set(f"{len(rows)} record(s)  •  Total OT: {tot_ot:.2f} hrs")

    def _verify_admin(self) -> bool:
        pw = prompt_admin_password(self)
        if pw is None: return False
        if not self.auth_service.verify_admin_authorization(self.admin_username, pw):
            messagebox.showerror("Unauthorized", "Incorrect password.", parent=self); return False
        return True

    def _open_edit_dialog(self) -> None:
        sel = self.tree.selection()
        if not sel or not self._verify_admin(): return
        aid = int(sel[0]); vals = self.tree.item(sel[0], "values")
        dlg = tk.Toplevel(self); dlg.title(f"Regularize #{aid}"); dlg.configure(bg=COLORS["card"]); dlg.geometry("390x340"); dlg.transient(self.winfo_toplevel()); dlg.grab_set()
        b = tk.Frame(dlg, bg=COLORS["card"]); b.pack(fill="both", expand=True, padx=20, pady=16)
        sv = tk.StringVar(value=str(vals[10])); iv = tk.StringVar(value=str(vals[6])); ov = tk.StringVar(value="" if str(vals[7]) == "—" else str(vals[7])); nv = tk.StringVar(value="HR regularization")
        tk.Label(b, text="Status", bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w"); ttk.Combobox(b, textvariable=sv, values=["Present", "Late", "Half Day", "Absent"], state="readonly").pack(fill="x", pady=(2, 8))
        tk.Label(b, text="Check-In (HH:MM:SS)", bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w"); make_entry(b, iv).pack(fill="x", ipady=5, pady=(2, 8))
        tk.Label(b, text="Check-Out (HH:MM:SS)", bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w"); make_entry(b, ov).pack(fill="x", ipady=5, pady=(2, 8))
        tk.Label(b, text="Audit Note", bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w"); make_entry(b, nv).pack(fill="x", ipady=5, pady=(2, 12))

        def save():
            ok1, it = validate_time_hms(iv.get())
            if not ok1: messagebox.showwarning("Invalid", it, parent=dlg); return
            ot = ""
            if ov.get().strip():
                ok2, ot = validate_time_hms(ov.get())
                if not ok2: messagebox.showwarning("Invalid", ot, parent=dlg); return
            self.attendance_service.admin_edit_attendance(self.admin_username, aid, sv.get(), it, nv.get().strip(), ot, self.admin_role, str(vals[5]))
            dlg.destroy(); self._load_records()

        make_button(b, "Save Changes", command=save, variant="primary").pack(fill="x")

    def _open_manual_dialog(self) -> None:
        emps = self.repo.list_users(active_only=True)
        if not emps or not self._verify_admin(): return
        dlg = tk.Toplevel(self); dlg.title("Manual Entry"); dlg.configure(bg=COLORS["card"]); dlg.geometry("390x360"); dlg.transient(self.winfo_toplevel()); dlg.grab_set()
        b = tk.Frame(dlg, bg=COLORS["card"]); b.pack(fill="both", expand=True, padx=20, pady=16)
        choices = {f"{e['full_name']} ({e['user_id']})": e["user_id"] for e in emps}
        ev = tk.StringVar(value=next(iter(choices))); dv = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        iv = tk.StringVar(value="09:00:00"); ov = tk.StringVar(value="18:00:00"); sv = tk.StringVar(value="Present")
        for lbl, w in [("Employee", ttk.Combobox(b, textvariable=ev, values=list(choices), state="readonly")), ("Date", make_entry(b, dv)), ("Check-In", make_entry(b, iv)), ("Check-Out", make_entry(b, ov)), ("Status", ttk.Combobox(b, textvariable=sv, values=["Present", "Late", "Half Day", "Absent"], state="readonly"))]:
            tk.Label(b, text=lbl, bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w"); w.pack(fill="x", pady=(2, 7))

        def save():
            ok_d, d = validate_date(dv.get()); ok_i, it = validate_time_hms(iv.get())
            if not ok_d or not ok_i: messagebox.showwarning("Invalid", "Check date/time format.", parent=dlg); return
            ot = ""
            if ov.get().strip():
                ok_o, ot = validate_time_hms(ov.get())
                if not ok_o: messagebox.showwarning("Invalid", ot, parent=dlg); return
            try: self.attendance_service.admin_add_manual_attendance(self.admin_username, choices[ev.get()], d, it, sv.get(), "Manual HR entry", ot, self.admin_role)
            except DuplicateRecordError as exc: messagebox.showerror("Duplicate", str(exc), parent=dlg); return
            dlg.destroy(); self._load_records()

        make_button(b, "Save Entry", command=save, variant="primary").pack(fill="x", pady=(6, 0))

    def _delete_selected(self) -> None:
        sel = self.tree.selection()
        if sel and self._verify_admin() and messagebox.askyesno("Delete", f"Delete record #{sel[0]}?", parent=self):
            self.attendance_service.admin_delete_attendance(self.admin_username, int(sel[0]), self.admin_role); self._load_records()
