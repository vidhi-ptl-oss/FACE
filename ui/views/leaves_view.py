"""Employee Leave & WFH Request Management view."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from config.settings import LEAVE_TYPES
from database.repository import AttendanceRepository
from ui.theme import COLORS, font, make_button, make_card, make_entry, make_labeled_entry, make_page_header, make_scrollable_treeview
from utils.validators import validate_date


class LeavesView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, admin_username: str = "admin", admin_role: str = "SUPER_ADMIN") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.admin_username = admin_username; self.admin_role = admin_role; self._emp_map: dict[str, str] = {}
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Leave & WFH Management", "Submit, approve, or reject employee leave applications.")
        make_button(header.actions, "✓ Approve", command=lambda: self._decide("Approved"), variant="success", pady=7, padx=14).pack(side="left", padx=(0, 8))  # type: ignore[attr-defined]
        make_button(header.actions, "✕ Reject", command=lambda: self._decide("Rejected"), variant="danger", pady=7, padx=14).pack(side="left")  # type: ignore[attr-defined]

        body = tk.Frame(self, bg=COLORS["bg"]); body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=0, minsize=320); body.grid_columnconfigure(1, weight=1); body.grid_rowconfigure(0, weight=1)

        fc = make_card(body, padx=16, pady=14); fc.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        fb = fc.body  # type: ignore[attr-defined]
        tk.Label(fb, text="New Leave / WFH", bg=COLORS["card"], font=font(12, "bold")).pack(anchor="w", pady=(0, 10))
        self.emp_var = tk.StringVar(); self.type_var = tk.StringVar(value=LEAVE_TYPES[0])
        today = datetime.now().strftime("%Y-%m-%d")
        self.start_var = tk.StringVar(value=today); self.end_var = tk.StringVar(value=today); self.reason_var = tk.StringVar(); self.auto_var = tk.BooleanVar(value=False)

        tk.Label(fb, text="Employee", bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w")
        self.emp_combo = ttk.Combobox(fb, textvariable=self.emp_var, state="readonly", style="Modern.TCombobox"); self.emp_combo.pack(fill="x", pady=(2, 8))
        tk.Label(fb, text="Type", bg=COLORS["card"], font=font(9, "bold")).pack(anchor="w")
        ttk.Combobox(fb, textvariable=self.type_var, values=LEAVE_TYPES, state="readonly", style="Modern.TCombobox").pack(fill="x", pady=(2, 8))
        make_labeled_entry(fb, "Start Date (YYYY-MM-DD)", self.start_var)
        make_labeled_entry(fb, "End Date (YYYY-MM-DD)", self.end_var)
        make_labeled_entry(fb, "Reason", self.reason_var)
        tk.Checkbutton(fb, text="Immediately approve", variable=self.auto_var, bg=COLORS["card"], font=font(9)).pack(anchor="w", pady=(2, 10))
        make_button(fb, "Submit Request", command=self._submit, variant="primary", pady=8).pack(fill="x", pady=(0, 6))
        make_button(fb, "Delete Selected", command=self._delete, variant="secondary", pady=7).pack(fill="x")

        lc = make_card(body, padx=14, pady=12); lc.grid(row=0, column=1, sticky="nsew")
        lb = lc.body  # type: ignore[attr-defined]
        fbar = tk.Frame(lb, bg=COLORS["card"]); fbar.pack(fill="x", pady=(0, 8))
        self.filter_var = tk.StringVar(value="All")
        cmb = ttk.Combobox(fbar, textvariable=self.filter_var, values=["All", "Pending", "Approved", "Rejected"], state="readonly", width=12); cmb.pack(side="left", padx=(0, 10))
        cmb.bind("<<ComboboxSelected>>", lambda _e: self._load())
        self.search_var = tk.StringVar(); se = make_entry(fbar, self.search_var, width=22); se.pack(side="left", ipady=5); se.bind("<KeyRelease>", lambda _e: self._load())
        cols = [("id", "ID", 45, "center"), ("uid", "Emp ID", 90, "center"), ("name", "Employee", 145, "w"), ("type", "Type", 120, "center"), ("start", "Start", 90, "center"), ("end", "End", 90, "center"), ("status", "Status", 85, "center"), ("by", "By", 85, "center"), ("reason", "Reason", 150, "w")]
        tw, self.tree = make_scrollable_treeview(lb, cols, height=16); tw.pack(fill="both", expand=True)
        self.tree.tag_configure("Approved", foreground=COLORS["success_text"], background="#F0FDF4")
        self.tree.tag_configure("Pending", foreground=COLORS["warning_text"], background="#FFFBEB")
        self.tree.tag_configure("Rejected", foreground=COLORS["danger_text"], background="#FEF2F2")

    def refresh(self) -> None:
        emps = self.repo.list_users(active_only=True)
        self._emp_map = {f"{e['full_name']} ({e['user_id']})": e["user_id"] for e in emps}
        self.emp_combo.configure(values=list(self._emp_map))
        if self._emp_map and self.emp_var.get() not in self._emp_map: self.emp_var.set(next(iter(self._emp_map)))
        self._load()

    def _load(self) -> None:
        for i in self.tree.get_children(): self.tree.delete(i)
        for r in self.repo.list_leave_requests(self.filter_var.get(), self.search_var.get()):
            st = r["status"]
            self.tree.insert("", "end", iid=str(r["leave_id"]), values=(r["leave_id"], r["user_id"], r["full_name"], r["leave_type"], r["start_date"], r["end_date"], st, r.get("approved_by") or "—", r.get("reason", "")), tags=(st if st in {"Approved", "Pending", "Rejected"} else "even",))

    def _submit(self) -> None:
        uid = self._emp_map.get(self.emp_var.get(), "")
        if not uid: return
        ok1, sd = validate_date(self.start_var.get()); ok2, ed = validate_date(self.end_var.get())
        if not ok1 or not ok2 or ed < sd: messagebox.showwarning("Date Error", "Check start/end dates.", parent=self); return
        st = "Approved" if self.auto_var.get() else "Pending"
        self.repo.add_leave_request(uid, self.type_var.get(), sd, ed, self.reason_var.get(), st, self.admin_username if st == "Approved" else "")
        self.reason_var.set(""); self._load()

    def _decide(self, status: str) -> None:
        sel = self.tree.selection()
        if not sel: return
        self.repo.update_leave_status(int(sel[0]), status, self.admin_username)
        self.repo.log_audit(self.admin_username, f"LEAVE_{status.upper()}", f"id={sel[0]}", role=self.admin_role, entity="leave_requests")
        self._load()

    def _delete(self) -> None:
        sel = self.tree.selection()
        if sel and messagebox.askyesno("Delete", "Delete selected leave request?", parent=self):
            self.repo.delete_leave_request(int(sel[0])); self._load()
