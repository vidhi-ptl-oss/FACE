"""Executive Workforce Dashboard view."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from typing import Callable

from database.repository import AttendanceRepository
from ui.theme import COLORS, font, make_button, make_card, make_kpi_card, make_page_header, make_scrollable_treeview

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    _HAS_MPL = True
except ImportError:
    _HAS_MPL = False


class DashboardView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, on_navigate: Callable[[str], None], admin_username: str = "admin", admin_role: str = "SUPER_ADMIN") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.on_navigate = on_navigate; self.admin_username = admin_username; self.admin_role = admin_role
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Executive Workforce Dashboard", f"{self.admin_username} ({self.admin_role})  •  {datetime.now().strftime('%A, %d %B %Y')}")
        make_button(header.actions, "↻ Refresh", command=self.refresh, variant="secondary", pady=7, padx=14).pack(side="left", padx=(0, 8))  # type: ignore[attr-defined]
        make_button(header.actions, "◉ Open Attendance Kiosk", command=lambda: self.on_navigate("recognition"), variant="primary", pady=7, padx=16).pack(side="left")  # type: ignore[attr-defined]

        kpi_row = tk.Frame(self, bg=COLORS["bg"]); kpi_row.pack(fill="x", padx=24, pady=(0, 12))
        for i in range(5):
            kpi_row.grid_columnconfigure(i, weight=1, uniform="kpi")
        c1, self.val_total, self.sub_total = make_kpi_card(kpi_row, "Active Workforce", "0", "Across branches", COLORS["primary"], "👥"); c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        c2, self.val_present, self.sub_present = make_kpi_card(kpi_row, "Present Today", "0", "0 late", COLORS["success"], "✓"); c2.grid(row=0, column=1, sticky="nsew", padx=3)
        c3, self.val_in, self.sub_in = make_kpi_card(kpi_row, "Currently In", "0", "Avg 0.0h", COLORS["info"], "◷"); c3.grid(row=0, column=2, sticky="nsew", padx=3)
        c4, self.val_absent, self.sub_absent = make_kpi_card(kpi_row, "Absent / Leave", "0", "0 on leave", COLORS["danger"], "!"); c4.grid(row=0, column=3, sticky="nsew", padx=3)
        c5, self.val_pct, self.sub_pct = make_kpi_card(kpi_row, "Attendance Rate", "0.0%", "Compliance", COLORS["warning"], "%"); c5.grid(row=0, column=4, sticky="nsew", padx=(6, 0))

        self.charts_row = tk.Frame(self, bg=COLORS["bg"]); self.charts_row.pack(fill="x", padx=24, pady=(0, 12))
        self.charts_row.grid_columnconfigure(0, weight=3); self.charts_row.grid_columnconfigure(1, weight=2)
        tc = make_card(self.charts_row, padx=14, pady=10); tc.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(tc.body, text="Last 7 Days Trend (On-Time vs Late)", bg=COLORS["card"], fg=COLORS["text"], font=font(11, "bold")).pack(anchor="w", pady=(0, 4))  # type: ignore[attr-defined]
        self.trend_host = tk.Frame(tc.body, bg=COLORS["card"], height=200); self.trend_host.pack(fill="both", expand=True); self.trend_host.pack_propagate(False)  # type: ignore[attr-defined]
        dc = make_card(self.charts_row, padx=14, pady=10); dc.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(dc.body, text="Today's Workforce Breakdown", bg=COLORS["card"], fg=COLORS["text"], font=font(11, "bold")).pack(anchor="w", pady=(0, 4))  # type: ignore[attr-defined]
        self.donut_host = tk.Frame(dc.body, bg=COLORS["card"], height=200); self.donut_host.pack(fill="both", expand=True); self.donut_host.pack_propagate(False)  # type: ignore[attr-defined]

        tbl_card = make_card(self, padx=16, pady=12); tbl_card.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        th = tk.Frame(tbl_card.body, bg=COLORS["card"]); th.pack(fill="x", pady=(0, 6))  # type: ignore[attr-defined]
        tk.Label(th, text="Recent Check-In / Check-Out Activity", bg=COLORS["card"], fg=COLORS["text"], font=font(11, "bold")).pack(side="left")
        make_button(th, "View All →", command=lambda: self.on_navigate("records"), variant="ghost", pady=4, padx=10, font_size=9).pack(side="right")
        cols = [("user_id", "Emp ID", 95, "center"), ("name", "Employee Name", 165, "w"), ("branch", "Branch", 120, "w"), ("shift", "Shift", 110, "center"), ("date", "Date", 95, "center"), ("in", "Check-In", 82, "center"), ("out", "Check-Out", 82, "center"), ("hrs", "Hours", 62, "center"), ("status", "Status", 82, "center")]
        tw, self.tree = make_scrollable_treeview(tbl_card.body, cols, height=7); tw.pack(fill="both", expand=True)  # type: ignore[attr-defined]

    def refresh(self) -> None:
        s = self.repo.get_dashboard_stats()
        self.val_total.configure(text=str(s["total_users"])); self.sub_total.configure(text=f"{len(self.repo.list_branches())} branch(es) · {len(self.repo.list_departments())} dept(s)")
        self.val_present.configure(text=str(s["present_today"])); self.sub_present.configure(text=f"{s['late_today']} late arrival(s)")
        self.val_in.configure(text=str(s["currently_in"])); self.sub_in.configure(text=f"Avg {s['avg_hours']:.1f}h logged")
        self.val_absent.configure(text=str(s["absent_today"])); self.sub_absent.configure(text=f"{s['on_leave_today']} on approved leave")
        self.val_pct.configure(text=f"{s['percentage']:.1f}%"); self.sub_pct.configure(text=f"Date: {s['date']}")

        for item in self.tree.get_children():
            self.tree.delete(item)
        for idx, r in enumerate(self.repo.list_attendance(limit=15)):
            st = r.get("status", "Present")
            self.tree.insert("", "end", values=(r["user_id"], r["name"], r.get("branch", ""), r.get("shift_name", ""), r["date"], r["check_in_time"], r.get("check_out_time") or "—", f"{float(r.get('worked_hours', 0.0)):.2f}", st), tags=(st if st in {"Present", "Late", "Absent"} else ("even" if idx % 2 == 0 else "odd"),))
        self._render_charts(s)

    def _render_charts(self, s: dict) -> None:
        for ch in self.trend_host.winfo_children(): ch.destroy()
        for ch in self.donut_host.winfo_children(): ch.destroy()
        if not _HAS_MPL:
            return
        trend = self.repo.get_recent_trend(7)
        fig1 = Figure(figsize=(5.2, 2.1), dpi=96, facecolor="#FFFFFF"); ax1 = fig1.add_subplot(111)
        ax1.bar([d["label"] for d in trend], [max(0, d["present"] - d["late"]) for d in trend], color="#10B981", width=0.52, label="On Time")
        ax1.bar([d["label"] for d in trend], [d["late"] for d in trend], bottom=[max(0, d["present"] - d["late"]) for d in trend], color="#F59E0B", width=0.52, label="Late")
        ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False); ax1.legend(loc="upper left", frameon=False, fontsize=8, ncol=2); ax1.tick_params(labelsize=8)
        fig1.tight_layout(pad=0.9); c1 = FigureCanvasTkAgg(fig1, master=self.trend_host); c1.draw(); c1.get_tk_widget().pack(fill="both", expand=True)

        fig2 = Figure(figsize=(3.4, 2.1), dpi=96, facecolor="#FFFFFF"); ax2 = fig2.add_subplot(111)
        p, lv, ab = s["present_today"], s["on_leave_today"], s["absent_today"]
        if p == 0 and lv == 0 and ab == 0:
            ax2.pie([1], colors=["#E2E8F0"], wedgeprops={"width": 0.36, "edgecolor": "white"})
            ax2.text(0, 0, "No Data", ha="center", va="center", fontsize=10, color="#64748B", fontweight="bold")
        else:
            vals, clrs, lbls = zip(*[(v, c, l) for v, c, l in [(p, "#10B981", f"Present ({p})"), (lv, "#0EA5E9", f"Leave ({lv})"), (ab, "#EF4444", f"Absent ({ab})")] if v > 0])
            ax2.pie(vals, colors=clrs, startangle=90, wedgeprops={"width": 0.36, "edgecolor": "white", "linewidth": 2})
            ax2.text(0, 0.05, f"{s['percentage']:.0f}%", ha="center", va="center", fontsize=13, fontweight="bold")
            ax2.legend(lbls, loc="lower center", bbox_to_anchor=(0.5, -0.2), ncol=3, frameon=False, fontsize=7.5)
        fig2.tight_layout(pad=0.7); c2 = FigureCanvasTkAgg(fig2, master=self.donut_host); c2.draw(); c2.get_tk_widget().pack(fill="both", expand=True)
