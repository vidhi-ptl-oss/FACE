"""Enterprise payroll-ready Daily/Monthly reports, CSV/Excel/PDF exports, and print dispatch."""

from __future__ import annotations

import os
import platform
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from config.settings import REPORTS_DIR, ensure_directories
from database.repository import AttendanceRepository
from utils.logger import get_logger

logger = get_logger("services.reports")


class ReportService:
    def __init__(self, repo: AttendanceRepository, output_dir: Path | str | None = None) -> None:
        ensure_directories()
        self.repo = repo
        self.output_dir = Path(output_dir) if output_dir else REPORTS_DIR
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def build_daily_report(self, date_str: str, department: str = "All", branch: str = "All") -> tuple[pd.DataFrame, dict[str, Any]]:
        employees = self.repo.list_users(department=department, branch=branch, active_only=True)
        records = self.repo.list_attendance(date_str=date_str, department=department, branch=branch)
        by_user = {r["user_id"]: r for r in records}
        approved_leaves = self.repo.get_approved_leaves_on_date(date_str)
        holiday = self.repo.get_holiday_on_date(date_str)

        rows, present_cnt, late_cnt, leave_cnt, absent_cnt, total_hours, total_ot = [], 0, 0, 0, 0, 0.0, 0.0
        for emp in employees:
            uid = emp["user_id"]
            rec = by_user.get(uid)
            if rec:
                st = rec["status"]
                if st == "Late":
                    late_cnt += 1; present_cnt += 1
                elif st in {"Present", "Half Day"}:
                    present_cnt += 1
                else:
                    absent_cnt += 1
                hrs = float(rec.get("worked_hours", 0.0) or 0.0)
                ot = float(rec.get("overtime_hours", 0.0) or 0.0)
                total_hours += hrs; total_ot += ot
                rows.append({"Employee ID": uid, "Full Name": emp["full_name"], "Department": emp["department"], "Branch": emp.get("branch", ""), "Shift": rec.get("shift_name") or emp.get("shift_name", ""), "Check-In": rec["check_in_time"], "Check-Out": rec.get("check_out_time") or "—", "Hours": round(hrs, 2), "OT (Hrs)": round(ot, 2), "Status": st, "Source": rec.get("source", "Biometric-LBPH")})
            elif uid in approved_leaves:
                leave_cnt += 1
                rows.append({"Employee ID": uid, "Full Name": emp["full_name"], "Department": emp["department"], "Branch": emp.get("branch", ""), "Shift": emp.get("shift_name", ""), "Check-In": "—", "Check-Out": "—", "Hours": 0.0, "OT (Hrs)": 0.0, "Status": "On Leave", "Source": approved_leaves[uid]["leave_type"]})
            elif holiday:
                rows.append({"Employee ID": uid, "Full Name": emp["full_name"], "Department": emp["department"], "Branch": emp.get("branch", ""), "Shift": emp.get("shift_name", ""), "Check-In": "—", "Check-Out": "—", "Hours": 0.0, "OT (Hrs)": 0.0, "Status": "Holiday", "Source": holiday["title"]})
            else:
                absent_cnt += 1
                rows.append({"Employee ID": uid, "Full Name": emp["full_name"], "Department": emp["department"], "Branch": emp.get("branch", ""), "Shift": emp.get("shift_name", ""), "Check-In": "—", "Check-Out": "—", "Hours": 0.0, "OT (Hrs)": 0.0, "Status": "Absent", "Source": "—"})

        df = pd.DataFrame(rows)
        denom = max(len(employees) - leave_cnt, 0)
        pct = 100.0 if (holiday and present_cnt == 0) else round((present_cnt / denom * 100.0) if denom > 0 else 0.0, 1)
        return df, {"report_type": "Daily Workforce Attendance Report", "period": date_str, "department": department, "branch": branch, "total_users": len(employees), "present": present_cnt, "late": late_cnt, "on_leave": leave_cnt, "absent": absent_cnt, "total_hours": round(total_hours, 2), "total_overtime": round(total_ot, 2), "percentage": pct}

    def build_monthly_report(self, month_prefix: str, department: str = "All", branch: str = "All") -> tuple[pd.DataFrame, dict[str, Any]]:
        employees = self.repo.list_users(department=department, branch=branch, active_only=True)
        records = self.repo.list_attendance(month_prefix=month_prefix, department=department, branch=branch)
        holidays = self.repo.list_holidays(month_prefix=month_prefix)
        holiday_dates = {h["holiday_date"] for h in holidays}
        working_dates = [d for d in self.repo.get_distinct_attendance_dates_in_month(month_prefix) if d not in holiday_dates]
        leave_map = self.repo.get_approved_leave_dates_in_month(month_prefix)
        total_working_days = len(working_dates)

        grouped: dict[str, dict[str, float]] = {}
        for rec in records:
            b = grouped.setdefault(rec["user_id"], {"present": 0, "late": 0, "half_day": 0, "hours": 0.0, "ot": 0.0})
            st = rec["status"]
            if st == "Present":
                b["present"] += 1
            elif st == "Late":
                b["late"] += 1; b["present"] += 1
            elif st == "Half Day":
                b["half_day"] += 1; b["present"] += 0.5
            b["hours"] += float(rec.get("worked_hours", 0.0) or 0.0)
            b["ot"] += float(rec.get("overtime_hours", 0.0) or 0.0)

        rows, pct_sum, total_ot_all = [], 0.0, 0.0
        for emp in employees:
            uid = emp["user_id"]
            stats = grouped.get(uid, {"present": 0, "late": 0, "half_day": 0, "hours": 0.0, "ot": 0.0})
            approved_days = len([d for d in leave_map.get(uid, set()) if d not in holiday_dates])
            eff_present = float(stats["present"])
            absent_days = max(0.0, total_working_days - eff_present - approved_days)
            pct = min(round(((eff_present + approved_days) / total_working_days) * 100.0, 1), 100.0) if total_working_days > 0 else 0.0
            pct_sum += pct; total_ot_all += stats["ot"]
            rows.append({"Employee ID": uid, "Full Name": emp["full_name"], "Department": emp["department"], "Branch": emp.get("branch", ""), "Shift": emp.get("shift_name", ""), "Working Days": total_working_days, "Present": round(eff_present, 1), "Late": int(stats["late"]), "Half Day": int(stats["half_day"]), "Leave": approved_days, "Holidays": len(holiday_dates), "Absent": round(absent_days, 1), "Total Hrs": round(stats["hours"], 2), "OT Hrs": round(stats["ot"], 2), "Attendance (%)": pct})

        return pd.DataFrame(rows), {"report_type": "Monthly Payroll Attendance Summary", "period": month_prefix, "department": department, "branch": branch, "total_users": len(employees), "working_days": total_working_days, "holidays": len(holiday_dates), "total_overtime": round(total_ot_all, 2), "average_percentage": round((pct_sum / len(employees)) if employees else 0.0, 1)}

    def _default_filename(self, prefix: str, period: str, ext: str) -> Path:
        return self.output_dir / f"{prefix}_{period.replace('/', '-').replace(':', '-')}_{datetime.now().strftime('%H%M%S')}.{ext}"

    def export_csv(self, df: pd.DataFrame, filepath: Path | str | None = None, prefix: str = "workforce_report", period: str = "report") -> Path:
        target = Path(filepath) if filepath else self._default_filename(prefix, period, "csv")
        target.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(target, index=False, encoding="utf-8-sig")
        return target

    def export_excel(self, df: pd.DataFrame, summary: dict[str, Any], company_name: str = "GlobalTech Solutions Pvt. Ltd.", filepath: Path | str | None = None, prefix: str = "workforce_report") -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        target = Path(filepath) if filepath else self._default_filename(prefix, str(summary.get("period", "report")), "xlsx")
        target.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook(); ws = wb.active; ws.title = "Payroll Attendance"
        thin = Side(style="thin", color="CBD5E1"); border = Border(left=thin, right=thin, top=thin, bottom=thin)
        last_col = get_column_letter(max(len(df.columns), 1))

        ws.merge_cells(f"A1:{last_col}1")
        ws["A1"] = f"{company_name}  —  {summary.get('report_type', 'Attendance Report')}"
        ws["A1"].font = Font(name="Segoe UI", size=15, bold=True, color="FFFFFF")
        ws["A1"].fill = PatternFill("solid", fgColor="0F172A")
        ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[1].height = 34

        ws.merge_cells(f"A2:{last_col}2")
        ws["A2"] = f"Period: {summary.get('period')}  |  Branch: {summary.get('branch', 'All')}  |  Dept: {summary.get('department', 'All')}  |  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        ws["A2"].fill = PatternFill("solid", fgColor="E2E8F0")
        ws["A2"].font = Font(name="Segoe UI", size=9.5, color="1E293B")
        ws.row_dimensions[2].height = 22

        header_row = 4
        for ci, col_name in enumerate(df.columns, start=1):
            c = ws.cell(row=header_row, column=ci, value=str(col_name))
            c.font = Font(name="Segoe UI", size=9.5, bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1D4ED8")
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = border

        for ri, rec in enumerate(df.to_dict(orient="records"), start=header_row + 1):
            for ci, col_name in enumerate(df.columns, start=1):
                c = ws.cell(row=ri, column=ci, value=rec[col_name])
                c.font = Font(name="Segoe UI", size=9.5, color="0F172A")
                c.border = border
                c.alignment = Alignment(horizontal="left" if col_name in {"Full Name", "Department", "Branch", "Shift"} else "center", vertical="center")
        for ci, col_name in enumerate(df.columns, start=1):
            max_len = max([len(str(col_name))] + [len(v) for v in df[col_name].astype(str).tolist()])
            ws.column_dimensions[get_column_letter(ci)].width = min(max(max_len + 3, 10), 34)
        ws.freeze_panes = f"A{header_row + 1}"
        wb.save(target)
        return target

    def export_pdf(self, df: pd.DataFrame, summary: dict[str, Any], institution_name: str = "GlobalTech Solutions Pvt. Ltd.", filepath: Path | str | None = None, prefix: str = "workforce_report") -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        target = Path(filepath) if filepath else self._default_filename(prefix, str(summary.get("period", "report")), "pdf")
        target.parent.mkdir(parents=True, exist_ok=True)

        def _footer(canvas, doc_obj):
            canvas.saveState(); canvas.setFont("Helvetica", 7.5); canvas.setFillColor(colors.HexColor("#64748B"))
            canvas.drawString(1.0 * cm, 0.7 * cm, f"CONFIDENTIAL — INTERNAL HR USE ONLY  |  {institution_name}")
            canvas.drawRightString(landscape(A4)[0] - 1.0 * cm, 0.7 * cm, f"Page {doc_obj.page}")
            canvas.restoreState()

        doc = SimpleDocTemplate(str(target), pagesize=landscape(A4), rightMargin=1.0 * cm, leftMargin=1.0 * cm, topMargin=1.0 * cm, bottomMargin=1.3 * cm)
        styles = getSampleStyleSheet()
        elements = [
            Paragraph(f"{institution_name} — {summary.get('report_type', 'Attendance Report')}", ParagraphStyle("T", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#0F172A"))),
            Paragraph(f"<b>Period:</b> {summary.get('period')} &nbsp;|&nbsp; <b>Branch:</b> {summary.get('branch', 'All')} &nbsp;|&nbsp; <b>Department:</b> {summary.get('department', 'All')}", ParagraphStyle("S", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#475569"))),
            Spacer(1, 8),
        ]
        if not df.empty:
            data = [list(df.columns)] + [[str(v) if v is not None else "" for v in row] for row in df.itertuples(index=False, name=None)]
            cw = (landscape(A4)[0] - 2.0 * cm) / len(df.columns)
            t = Table(data, colWidths=[cw] * len(df.columns), repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.0),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ]))
            elements.append(t)
        doc.build(elements, onFirstPage=_footer, onLaterPages=_footer)
        return target

    @staticmethod
    def print_file(filepath: Path | str) -> tuple[bool, str]:
        path = Path(filepath)
        if not path.exists():
            return False, "Report file does not exist."
        try:
            if platform.system() == "Windows":
                try:
                    os.startfile(str(path), "print")  # type: ignore[attr-defined]
                    return True, f"Sent '{path.name}' to default printer."
                except OSError:
                    os.startfile(str(path))  # type: ignore[attr-defined]
                    return True, f"Opened '{path.name}' for printing."
            subprocess.run(["lp" if platform.system() != "Darwin" else "lpr", str(path)], check=True)
            return True, f"Sent '{path.name}' to printer."
        except Exception as exc:
            return False, f"Could not print automatically: {exc}"
