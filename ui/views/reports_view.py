"""Enterprise Payroll Reports & Analytics view."""

from __future__ import annotations

import os
import platform
import subprocess
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any

import pandas as pd

from config.settings import DEFAULT_COMPANY_NAME, REPORTS_DIR
from database.repository import AttendanceRepository
from services.report_service import ReportService
from ui.theme import COLORS, font, make_button, make_card, make_entry, make_page_header, make_scrollable_treeview
from utils.validators import validate_date

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    _HAS_MPL = True
except ImportError:
    _HAS_MPL = False


class ReportsView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, report_service: ReportService) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.report_service = report_service; self._current_df = pd.DataFrame(); self._current_summary: dict[str, Any] = {}
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Payroll Reports & Analytics", "Daily roster & monthly payroll summaries with overtime, leaves & holidays.")
        make_button(header.actions, "Open Reports Folder", command=self._open_folder, variant="secondary", pady=7, padx=14).pack(side="left")  # type: ignore[attr-defined]

        ctrl = make_card(self, padx=14, pady=10); ctrl.pack(fill="x", padx=24, pady=(0, 12))
        cb = ctrl.body  # type: ignore[attr-defined]
        self.type_var = tk.StringVar(value="Monthly")
        tc = ttk.Combobox(cb, textvariable=self.type_var, values=["Daily", "Monthly"], state="readonly", width=10); tc.pack(side="left", padx=(0, 8))
        tc.bind("<<ComboboxSelected>>", lambda _e: self._on_type())
        self.period_var = tk.StringVar(value=datetime.now().strftime("%Y-%m")); make_entry(cb, self.period_var, width=12).pack(side="left", ipady=5, padx=(0, 8))
        self.branch_var = tk.StringVar(value="All"); self.branch_cb = ttk.Combobox(cb, textvariable=self.branch_var, values=["All"], state="readonly", width=16); self.branch_cb.pack(side="left", padx=(0, 8))
        self.dept_var = tk.StringVar(value="All"); self.dept_cb = ttk.Combobox(cb, textvariable=self.dept_var, values=["All"], state="readonly", width=16); self.dept_cb.pack(side="left", padx=(0, 8))
        make_button(cb, "Generate", command=self.generate, variant="primary", pady=6).pack(side="left")

        exp = tk.Frame(self, bg=COLORS["bg"]); exp.pack(fill="x", padx=24, pady=(0, 10))
        self.summary_var = tk.StringVar(value="")
        tk.Label(exp, textvariable=self.summary_var, bg=COLORS["bg"], fg=COLORS["text"], font=font(9, "bold")).pack(side="left")
        make_button(exp, "🖨 Print PDF", command=self._print_pdf, variant="dark", pady=6).pack(side="right", padx=(6, 0))
        make_button(exp, "Export PDF", command=self._exp_pdf, variant="danger", pady=6).pack(side="right", padx=(6, 0))
        make_button(exp, "Export Excel", command=self._exp_xls, variant="success", pady=6).pack(side="right", padx=(6, 0))
        make_button(exp, "Export CSV", command=self._exp_csv, variant="secondary", pady=6).pack(side="right")

        body = tk.Frame(self, bg=COLORS["bg"]); body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=3); body.grid_columnconfigure(1, weight=2); body.grid_rowconfigure(0, weight=1)
        tc2 = make_card(body, padx=10, pady=10); tc2.grid(row=0, column=0, sticky="nsew", padx=(0, 8)); self.table_host = tc2.body  # type: ignore[attr-defined]
        cc = make_card(body, padx=12, pady=12); cc.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(cc.body, text="Department Compliance (%)", bg=COLORS["card"], font=font(11, "bold")).pack(anchor="w", pady=(0, 6))  # type: ignore[attr-defined]
        self.chart_host = tk.Frame(cc.body, bg=COLORS["card"]); self.chart_host.pack(fill="both", expand=True)  # type: ignore[attr-defined]

    def refresh(self) -> None:
        self.dept_cb.configure(values=["All"] + self.repo.list_departments())
        self.branch_cb.configure(values=["All"] + self.repo.list_branches())
        self.generate(True)

    def _on_type(self) -> None:
        self.period_var.set(datetime.now().strftime("%Y-%m-%d" if self.type_var.get() == "Daily" else "%Y-%m"))
        self.generate(True)

    def generate(self, silent: bool = False) -> None:
        rt, p = self.type_var.get(), self.period_var.get().strip()
        if rt == "Daily":
            ok, msg = validate_date(p)
            if not ok:
                if not silent: messagebox.showwarning("Invalid Date", msg, parent=self)
                return
            df, sm = self.report_service.build_daily_report(p, self.dept_var.get(), self.branch_var.get())
            self.summary_var.set(f"Daily ({p}) • Emp: {sm['total_users']} | Present: {sm['present']} | Leave: {sm['on_leave']} | {sm['percentage']}%")
        else:
            if len(p) != 7 or p[4] != "-": return
            df, sm = self.report_service.build_monthly_report(p, self.dept_var.get(), self.branch_var.get())
            self.summary_var.set(f"Monthly ({p}) • Work Days: {sm['working_days']} | Holidays: {sm['holidays']} | OT: {sm['total_overtime']}h | Avg: {sm['average_percentage']}%")
        self._current_df, self._current_summary = df, sm
        for ch in self.table_host.winfo_children(): ch.destroy()
        for ch in self.chart_host.winfo_children(): ch.destroy()
        if not df.empty:
            cols = [(c, c, 115 if c in {"Full Name", "Department", "Branch"} else 72, "w" if c in {"Full Name", "Department", "Branch"} else "center") for c in df.columns]
            tw, tree = make_scrollable_treeview(self.table_host, cols, height=16); tw.pack(fill="both", expand=True)
            for row in df.itertuples(index=False, name=None): tree.insert("", "end", values=row)
            if _HAS_MPL and "Department" in df.columns:
                grp = df.groupby("Department")["Status"].apply(lambda s: (s.isin(["Present", "Late", "Half Day", "On Leave", "Holiday"]).sum() / max(len(s), 1)) * 100.0) if rt == "Daily" else df.groupby("Department")["Attendance (%)"].mean()
                fig = Figure(figsize=(4.0, 3.4), dpi=96, facecolor="#FFFFFF"); ax = fig.add_subplot(111)
                ax.barh([d[:15] for d in grp.index], [float(v) for v in grp.values], color="#1D4ED8", height=0.55)
                ax.set_xlim(0, 112); ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False); fig.tight_layout(pad=1.0)
                c = FigureCanvasTkAgg(fig, master=self.chart_host); c.draw(); c.get_tk_widget().pack(fill="both", expand=True)

    def _comp(self) -> str: return self.repo.get_setting("institution_name", DEFAULT_COMPANY_NAME)
    def _exp_csv(self) -> None:
        if self._current_df.empty: return
        d = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialdir=str(REPORTS_DIR), filetypes=[("CSV", "*.csv")])
        if d: self.report_service.export_csv(self._current_df, d); messagebox.showinfo("Saved", d, parent=self)
    def _exp_xls(self) -> None:
        if self._current_df.empty: return
        d = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx", initialdir=str(REPORTS_DIR), filetypes=[("Excel", "*.xlsx")])
        if d: self.report_service.export_excel(self._current_df, self._current_summary, self._comp(), d); messagebox.showinfo("Saved", d, parent=self)
    def _exp_pdf(self) -> None:
        if self._current_df.empty: return
        d = filedialog.asksaveasfilename(parent=self, defaultextension=".pdf", initialdir=str(REPORTS_DIR), filetypes=[("PDF", "*.pdf")])
        if d: self.report_service.export_pdf(self._current_df, self._current_summary, self._comp(), d); messagebox.showinfo("Saved", d, parent=self)
    def _print_pdf(self) -> None:
        if self._current_df.empty: return
        p = self.report_service.export_pdf(self._current_df, self._current_summary, self._comp(), prefix="print_payroll")
        ok, msg = self.report_service.print_file(p); (messagebox.showinfo if ok else messagebox.showwarning)("Print", msg, parent=self)
    @staticmethod
    def _open_folder() -> None:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        try: os.startfile(str(REPORTS_DIR)) if platform.system() == "Windows" else subprocess.run(["xdg-open", str(REPORTS_DIR)], check=False)  # type: ignore[attr-defined]
        except Exception: pass
