"""Shift Management & Corporate Holiday Calendar view."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from config.settings import BRANCHES
from database.repository import AttendanceRepository, DuplicateRecordError
from ui.theme import COLORS, font, make_button, make_card, make_labeled_entry, make_page_header, make_scrollable_treeview
from utils.validators import validate_date, validate_time_hm


class ShiftsView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, admin_username: str = "admin", admin_role: str = "SUPER_ADMIN") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.admin_username = admin_username; self.admin_role = admin_role; self._sel_shift: int | None = None
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        make_page_header(self, "Shifts & Holiday Calendar", "Configure work shifts, grace periods, full/half-day baselines, and company holidays.")
        body = tk.Frame(self, bg=COLORS["bg"]); body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=3); body.grid_columnconfigure(1, weight=2); body.grid_rowconfigure(0, weight=1)

        sc = make_card(body, padx=14, pady=12); sc.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        sb = sc.body  # type: ignore[attr-defined]
        tk.Label(sb, text="Work Shifts", bg=COLORS["card"], font=font(12, "bold")).pack(anchor="w", pady=(0, 8))
        self.s_name = tk.StringVar(); self.s_start = tk.StringVar(value="09:00"); self.s_end = tk.StringVar(value="18:00")
        self.s_grace = tk.StringVar(value="15"); self.s_full = tk.StringVar(value="8.0"); self.s_half = tk.StringVar(value="4.0")
        grid = tk.Frame(sb, bg=COLORS["card"]); grid.pack(fill="x", pady=(0, 8))
        for i, (lbl, var) in enumerate([("Shift Name", self.s_name), ("Start HH:MM", self.s_start), ("End HH:MM", self.s_end), ("Grace (min)", self.s_grace), ("Full (hrs)", self.s_full), ("Half (hrs)", self.s_half)]):
            grid.grid_columnconfigure(i % 3, weight=1)
            f = tk.Frame(grid, bg=COLORS["card"]); f.grid(row=i // 3, column=i % 3, sticky="ew", padx=4)
            make_labeled_entry(f, lbl, var, pady=(0, 6))
        br = tk.Frame(sb, bg=COLORS["card"]); br.pack(fill="x", pady=(0, 8))
        for t, cmd, v in [("＋ Add Shift", self._add_shift, "primary"), ("Update", self._upd_shift, "success"), ("Delete", self._del_shift, "danger")]:
            make_button(br, t, command=cmd, variant=v, pady=6).pack(side="left", padx=(0, 6))
        tw, self.stree = make_scrollable_treeview(sb, [("id", "ID", 40, "center"), ("name", "Shift Name", 145, "w"), ("start", "Start", 70, "center"), ("end", "End", 70, "center"), ("grace", "Grace", 65, "center"), ("full", "Full(h)", 65, "center"), ("half", "Half(h)", 65, "center")], height=11)
        tw.pack(fill="both", expand=True); self.stree.bind("<<TreeviewSelect>>", self._on_shift_sel)

        hc = make_card(body, padx=14, pady=12); hc.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        hb = hc.body  # type: ignore[attr-defined]
        tk.Label(hb, text="Corporate Holidays", bg=COLORS["card"], font=font(12, "bold")).pack(anchor="w", pady=(0, 8))
        self.h_date = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d")); self.h_title = tk.StringVar(); self.h_branch = tk.StringVar(value="All Branches")
        make_labeled_entry(hb, "Date (YYYY-MM-DD)", self.h_date)
        make_labeled_entry(hb, "Title", self.h_title)
        ttk.Combobox(hb, textvariable=self.h_branch, values=["All Branches"] + BRANCHES, state="readonly").pack(fill="x", pady=(0, 8))
        hb_btns = tk.Frame(hb, bg=COLORS["card"]); hb_btns.pack(fill="x", pady=(0, 8))
        make_button(hb_btns, "＋ Add Holiday", command=self._add_hol, variant="primary", pady=6).pack(side="left", padx=(0, 6))
        make_button(hb_btns, "Delete", command=self._del_hol, variant="danger", pady=6).pack(side="left")
        twh, self.htree = make_scrollable_treeview(hb, [("id", "ID", 40, "center"), ("date", "Date", 90, "center"), ("title", "Title", 140, "w"), ("branch", "Branch", 100, "center")], height=11); twh.pack(fill="both", expand=True)

    def refresh(self) -> None:
        for i in self.stree.get_children(): self.stree.delete(i)
        for s in self.repo.list_shifts(False): self.stree.insert("", "end", iid=str(s["shift_id"]), values=(s["shift_id"], s["shift_name"], s["start_time"], s["end_time"], s["grace_minutes"], s["full_day_hours"], s["half_day_hours"]))
        for i in self.htree.get_children(): self.htree.delete(i)
        for h in self.repo.list_holidays(): self.htree.insert("", "end", iid=str(h["holiday_id"]), values=(h["holiday_id"], h["holiday_date"], h["title"], h["branch"]))

    def _parse(self):
        ok1, st = validate_time_hm(self.s_start.get()); ok2, et = validate_time_hm(self.s_end.get())
        if not self.s_name.get().strip() or not ok1 or not ok2: messagebox.showwarning("Invalid", "Check shift name and HH:MM times.", parent=self); return None
        try: return self.s_name.get().strip(), st, et, int(self.s_grace.get()), float(self.s_full.get()), float(self.s_half.get())
        except ValueError: messagebox.showwarning("Invalid", "Grace/hours must be numeric.", parent=self); return None

    def _add_shift(self) -> None:
        p = self._parse()
        if not p: return
        try: self.repo.add_shift(*p); self.refresh()
        except DuplicateRecordError as e: messagebox.showerror("Duplicate", str(e), parent=self)

    def _upd_shift(self) -> None:
        p = self._parse()
        if p and self._sel_shift: self.repo.update_shift(self._sel_shift, *p); self.refresh()

    def _del_shift(self) -> None:
        if self._sel_shift and messagebox.askyesno("Delete", "Delete selected shift?", parent=self): self.repo.delete_shift(self._sel_shift); self._sel_shift = None; self.refresh()

    def _on_shift_sel(self, _e=None) -> None:
        sel = self.stree.selection()
        if not sel: return
        v = self.stree.item(sel[0], "values"); self._sel_shift = int(v[0])
        self.s_name.set(str(v[1])); self.s_start.set(str(v[2])); self.s_end.set(str(v[3])); self.s_grace.set(str(v[4])); self.s_full.set(str(v[5])); self.s_half.set(str(v[6]))

    def _add_hol(self) -> None:
        ok, d = validate_date(self.h_date.get())
        if not ok or not self.h_title.get().strip(): return
        try: self.repo.add_holiday(d, self.h_title.get().strip(), self.h_branch.get()); self.h_title.set(""); self.refresh()
        except DuplicateRecordError as e: messagebox.showerror("Duplicate", str(e), parent=self)

    def _del_hol(self) -> None:
        sel = self.htree.selection()
        if sel: self.repo.delete_holiday(int(sel[0])); self.refresh()
