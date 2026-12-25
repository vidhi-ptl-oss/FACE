"""Enterprise Employee Onboarding & Directory view."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Callable

from config.settings import BRANCHES, DEPARTMENTS, has_permission
from database.repository import AttendanceRepository, DuplicateRecordError
from services.dataset_service import DatasetService
from ui.theme import COLORS, font, make_button, make_card, make_entry, make_labeled_entry, make_page_header, make_scrollable_treeview
from utils.validators import validate_contact, validate_date, validate_email, validate_full_name, validate_user_id


class RegistrationView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, dataset_service: DatasetService, on_open_capture: Callable[[str], None], admin_username: str = "admin", admin_role: str = "SUPER_ADMIN") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.dataset_service = dataset_service; self.on_open_capture = on_open_capture
        self.admin_username = admin_username; self.admin_role = admin_role
        self._selected_user_id: str | None = None; self._shift_map: dict[str, int] = {}
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        make_page_header(self, "Employee Directory & Onboarding", "Manage employee profiles, branches, shift assignments, emails, and biometric datasets.")
        body = tk.Frame(self, bg=COLORS["bg"]); body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=0, minsize=365); body.grid_columnconfigure(1, weight=1); body.grid_rowconfigure(0, weight=1)

        fc = make_card(body, padx=18, pady=14); fc.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        fb = fc.body  # type: ignore[attr-defined]
        tk.Label(fb, text="Employee Profile", bg=COLORS["card"], fg=COLORS["text"], font=font(13, "bold")).pack(anchor="w", pady=(0, 8))

        self.id_var = tk.StringVar(); self.name_var = tk.StringVar(); self.email_var = tk.StringVar()
        self.dept_var = tk.StringVar(value=DEPARTMENTS[0]); self.role_var = tk.StringVar()
        self.branch_var = tk.StringVar(value=BRANCHES[0]); self.shift_var = tk.StringVar()
        self.contact_var = tk.StringVar(); self.doj_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))

        r1 = tk.Frame(fb, bg=COLORS["card"]); r1.pack(fill="x")
        l1 = tk.Frame(r1, bg=COLORS["card"]); l1.pack(side="left", fill="x", expand=True, padx=(0, 5)); make_labeled_entry(l1, "Employee ID *", self.id_var, pady=(0, 6))
        rr1 = tk.Frame(r1, bg=COLORS["card"]); rr1.pack(side="left", fill="x", expand=True, padx=(5, 0)); make_labeled_entry(rr1, "Date of Joining", self.doj_var, pady=(0, 6))
        make_labeled_entry(fb, "Full Name *", self.name_var, pady=(0, 6))
        make_labeled_entry(fb, "Work Email", self.email_var, pady=(0, 6))

        r2 = tk.Frame(fb, bg=COLORS["card"]); r2.pack(fill="x", pady=(0, 6))
        l2 = tk.Frame(r2, bg=COLORS["card"]); l2.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(l2, text="Department *", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
        ttk.Combobox(l2, textvariable=self.dept_var, values=DEPARTMENTS, style="Modern.TCombobox").pack(fill="x")
        rr2 = tk.Frame(r2, bg=COLORS["card"]); rr2.pack(side="left", fill="x", expand=True, padx=(5, 0)); make_labeled_entry(rr2, "Designation *", self.role_var, pady=(0, 0))

        r3 = tk.Frame(fb, bg=COLORS["card"]); r3.pack(fill="x", pady=(0, 6))
        l3 = tk.Frame(r3, bg=COLORS["card"]); l3.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(l3, text="Branch *", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
        ttk.Combobox(l3, textvariable=self.branch_var, values=BRANCHES, style="Modern.TCombobox").pack(fill="x")
        rr3 = tk.Frame(r3, bg=COLORS["card"]); rr3.pack(side="left", fill="x", expand=True, padx=(5, 0))
        tk.Label(rr3, text="Shift *", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
        self.shift_combo = ttk.Combobox(rr3, textvariable=self.shift_var, state="readonly", style="Modern.TCombobox"); self.shift_combo.pack(fill="x")

        make_labeled_entry(fb, "Contact Number", self.contact_var, pady=(0, 6))
        self.active_var = tk.BooleanVar(value=True)
        tk.Checkbutton(fb, text="Active Employee (unchecked = Inactive)", variable=self.active_var, bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9)).pack(anchor="w", pady=(0, 6))

        self.dataset_info_var = tk.StringVar(value="Biometric Dataset: Select or onboard an employee.")
        tk.Label(fb, textvariable=self.dataset_info_var, bg="#F8FAFC", fg=COLORS["text_secondary"], font=font(9), anchor="w", padx=10, pady=6, highlightbackground=COLORS["border"], highlightthickness=1).pack(fill="x", pady=(2, 10))

        b1 = tk.Frame(fb, bg=COLORS["card"]); b1.pack(fill="x", pady=(0, 6))
        make_button(b1, "＋ Onboard", command=self._add_user, variant="primary", pady=7).pack(side="left", fill="x", expand=True, padx=(0, 4))
        make_button(b1, "Save Update", command=self._update_user, variant="success", pady=7).pack(side="left", fill="x", expand=True, padx=(4, 0))
        b2 = tk.Frame(fb, bg=COLORS["card"]); b2.pack(fill="x", pady=(0, 6))
        make_button(b2, "Clear", command=self._clear_form, variant="secondary", pady=7).pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.btn_del = make_button(b2, "Delete Permanently", command=self._delete_user, variant="danger", pady=7); self.btn_del.pack(side="left", fill="x", expand=True, padx=(4, 0))
        if not has_permission(self.admin_role, "delete_employee"): self.btn_del.configure(state="disabled")
        self.btn_cap = make_button(fb, "📷 Capture Face Biometrics", command=self._launch_capture, variant="dark", pady=9); self.btn_cap.pack(fill="x", pady=(4, 0))
        if not has_permission(self.admin_role, "capture"): self.btn_cap.configure(state="disabled")

        lc = make_card(body, padx=16, pady=14); lc.grid(row=0, column=1, sticky="nsew")
        lb = lc.body  # type: ignore[attr-defined]
        fbar = tk.Frame(lb, bg=COLORS["card"]); fbar.pack(fill="x", pady=(0, 10))
        tk.Label(fbar, text="Search:", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(side="left", padx=(0, 4))
        self.search_var = tk.StringVar(); se = make_entry(fbar, textvariable=self.search_var, width=18); se.pack(side="left", ipady=5, padx=(0, 10)); se.bind("<KeyRelease>", lambda _e: self._load_table())
        self.filter_branch_var = tk.StringVar(value="All")
        self.filter_branch_combo = ttk.Combobox(fbar, textvariable=self.filter_branch_var, values=["All"], state="readonly", width=15, style="Modern.TCombobox"); self.filter_branch_combo.pack(side="left", padx=(0, 8))
        self.filter_branch_combo.bind("<<ComboboxSelected>>", lambda _e: self._load_table())
        self.show_inactive_var = tk.BooleanVar(value=False)
        tk.Checkbutton(fbar, text="Show Inactive", variable=self.show_inactive_var, command=self._load_table, bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9)).pack(side="left")
        self.count_lbl = tk.Label(fbar, text="0", bg=COLORS["card"], fg=COLORS["text_muted"], font=font(9, "bold")); self.count_lbl.pack(side="right")

        cols = [("user_id", "Emp ID", 95, "center"), ("full_name", "Full Name", 155, "w"), ("department", "Department", 130, "w"), ("course", "Designation", 115, "w"), ("branch", "Branch", 120, "w"), ("shift", "Shift", 105, "center"), ("images", "Faces", 55, "center"), ("state", "Status", 70, "center")]
        tw, self.tree = make_scrollable_treeview(lb, cols, height=18); tw.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def refresh(self) -> None:
        shifts = self.repo.list_shifts(active_only=True)
        self._shift_map = {f"{s['shift_name']} ({s['start_time']}-{s['end_time']})": int(s["shift_id"]) for s in shifts}
        labels = list(self._shift_map.keys()); self.shift_combo.configure(values=labels)
        if labels and self.shift_var.get() not in labels: self.shift_var.set(labels[0])
        branches = ["All"] + sorted(set(self.repo.list_branches())); self.filter_branch_combo.configure(values=branches)
        self._load_table()

    def _load_table(self) -> None:
        for i in self.tree.get_children(): self.tree.delete(i)
        emps = self.repo.list_users(search=self.search_var.get(), branch=self.filter_branch_var.get(), active_only=not self.show_inactive_var.get())
        for idx, e in enumerate(emps):
            st = "Active" if int(e.get("is_active", 1)) else "Inactive"
            self.tree.insert("", "end", iid=e["user_id"], values=(e["user_id"], e["full_name"], e["department"], e["course"], e.get("branch", ""), e.get("shift_name", ""), self.dataset_service.count_images(e["user_id"]), st), tags=("Absent" if st == "Inactive" else ("even" if idx % 2 == 0 else "odd"),))
        self.count_lbl.configure(text=f"{len(emps)} emp(s)")

    def _validate(self):
        ok, uid = validate_user_id(self.id_var.get())
        if not ok: messagebox.showwarning("Validation", uid, parent=self); return None
        ok, name = validate_full_name(self.name_var.get())
        if not ok: messagebox.showwarning("Validation", name, parent=self); return None
        ok, email = validate_email(self.email_var.get())
        if not ok: messagebox.showwarning("Validation", email, parent=self); return None
        ok, contact = validate_contact(self.contact_var.get())
        if not ok: messagebox.showwarning("Validation", contact, parent=self); return None
        ok, doj = validate_date(self.doj_var.get())
        if not ok: messagebox.showwarning("Validation", f"Joining date: {doj}", parent=self); return None
        if not self.dept_var.get().strip() or not self.role_var.get().strip() or not self.branch_var.get().strip():
            messagebox.showwarning("Validation", "Department, Designation, and Branch are required.", parent=self); return None
        return {"user_id": uid, "full_name": name, "email": email, "department": self.dept_var.get().strip(), "course": self.role_var.get().strip(), "branch": self.branch_var.get().strip(), "shift_id": self._shift_map.get(self.shift_var.get()), "contact_number": contact, "date_of_joining": doj, "is_active": self.active_var.get()}

    def _add_user(self) -> None:
        d = self._validate()
        if not d: return
        folder = str(self.dataset_service.get_user_dir(d["user_id"], create=True))
        try:
            self.repo.add_user(d["user_id"], d["full_name"], d["department"], d["course"], d["contact_number"], folder, d["email"], d["branch"], d["shift_id"], d["date_of_joining"])
            self.repo.log_audit(self.admin_username, "ONBOARD_EMPLOYEE", f"{d['user_id']} ({d['branch']})", role=self.admin_role, entity="users")
        except DuplicateRecordError as exc:
            messagebox.showerror("Duplicate ID", str(exc), parent=self); return
        self._selected_user_id = d["user_id"]; self.refresh()
        if has_permission(self.admin_role, "capture") and messagebox.askyesno("Onboarded", f"{d['full_name']} onboarded.\n\nCapture biometric face samples now?", parent=self):
            self.on_open_capture(d["user_id"])

    def _update_user(self) -> None:
        if not self._selected_user_id: return
        d = self._validate()
        if not d or d["user_id"] != self._selected_user_id: return
        self.repo.update_user(self._selected_user_id, d["full_name"], d["department"], d["course"], d["contact_number"], email=d["email"], branch=d["branch"], shift_id=d["shift_id"], date_of_joining=d["date_of_joining"], is_active=d["is_active"])
        self.repo.log_audit(self.admin_username, "UPDATE_EMPLOYEE", f"{d['user_id']} active={d['is_active']}", role=self.admin_role, entity="users")
        self.refresh(); messagebox.showinfo("Updated", "Employee profile saved.", parent=self)

    def _delete_user(self) -> None:
        if not has_permission(self.admin_role, "delete_employee") or not self._selected_user_id: return
        if messagebox.askyesno("Permanent Delete", f"Permanently delete {self._selected_user_id}?", parent=self):
            self.repo.delete_user(self._selected_user_id); self.dataset_service.delete_user_dataset(self._selected_user_id)
            self.repo.log_audit(self.admin_username, "DELETE_EMPLOYEE", self._selected_user_id, role=self.admin_role, entity="users")
            self._clear_form(); self.refresh()

    def _on_select(self, _e=None) -> None:
        sel = self.tree.selection()
        if not sel: return
        emp = self.repo.get_user(sel[0])
        if not emp: return
        self._selected_user_id = emp["user_id"]
        self.id_var.set(emp["user_id"]); self.name_var.set(emp["full_name"]); self.email_var.set(emp.get("email", ""))
        self.dept_var.set(emp["department"]); self.role_var.set(emp["course"]); self.branch_var.set(emp.get("branch", BRANCHES[0]))
        self.contact_var.set(emp.get("contact_number", "")); self.doj_var.set(emp.get("date_of_joining", ""))
        self.active_var.set(bool(int(emp.get("is_active", 1))))
        for lbl, sid in self._shift_map.items():
            if sid == emp.get("shift_id"): self.shift_var.set(lbl); break
        self.dataset_info_var.set(f"Biometric Dataset: {self.dataset_service.count_images(emp['user_id'])} image(s)")

    def _clear_form(self) -> None:
        self._selected_user_id = None; self.id_var.set(""); self.name_var.set(""); self.email_var.set(""); self.role_var.set(""); self.contact_var.set(""); self.active_var.set(True)

    def _launch_capture(self) -> None:
        uid = self._selected_user_id or self.id_var.get().strip().upper()
        if uid and self.repo.get_user(uid):
            self.on_open_capture(uid)
        else:
            messagebox.showinfo("Select Employee", "Onboard or select an employee first.", parent=self)
