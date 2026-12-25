"""Modern design system, ttk styles, and reusable widget factories for Tkinter."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

COLORS = {
    "sidebar_bg": "#0F172A", "sidebar_hover": "#1E293B", "sidebar_active": "#2563EB",
    "sidebar_text": "#CBD5E1", "sidebar_text_active": "#FFFFFF", "sidebar_muted": "#64748B",
    "bg": "#F1F5F9", "card": "#FFFFFF", "card_alt": "#F8FAFC", "border": "#E2E8F0",
    "text": "#0F172A", "text_secondary": "#475569", "text_muted": "#64748B",
    "secondary": "#E2E8F0", "primary": "#2563EB", "primary_hover": "#1D4ED8",
    "success": "#10B981", "success_bg": "#DCFCE7", "success_text": "#166534",
    "warning": "#F59E0B", "warning_bg": "#FEF3C7", "warning_text": "#92400E",
    "danger": "#EF4444", "danger_hover": "#DC2626", "danger_bg": "#FEE2E2", "danger_text": "#991B1B",
    "info": "#0EA5E9", "info_bg": "#E0F2FE", "info_text": "#075985",
    "dark_surface": "#0F172A", "dark_card": "#1E293B",
}
FONT_FAMILY = "Segoe UI"


def font(size: int = 10, weight: str = "normal") -> tuple[str, int, str]:
    return (FONT_FAMILY, size, weight)


def configure_ttk_styles(root: tk.Tk) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("Modern.Treeview", background=COLORS["card"], foreground=COLORS["text"], fieldbackground=COLORS["card"], rowheight=30, font=font(9), borderwidth=0, relief="flat")
    style.configure("Modern.Treeview.Heading", background="#F8FAFC", foreground=COLORS["text_secondary"], font=font(9, "bold"), borderwidth=0, relief="flat", padding=(8, 7))
    style.map("Modern.Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", "#1E3A8A")])
    style.configure("Modern.Horizontal.TProgressbar", troughcolor="#E2E8F0", background=COLORS["primary"], thickness=12, borderwidth=0)
    style.configure("Success.Horizontal.TProgressbar", troughcolor="#E2E8F0", background=COLORS["success"], thickness=12, borderwidth=0)
    style.configure("Modern.TCombobox", fieldbackground="#FFFFFF", background="#FFFFFF", foreground=COLORS["text"], bordercolor=COLORS["border"], padding=5, arrowsize=14)


def make_button(parent: tk.Widget, text: str, command: Callable[[], None] | None = None, variant: str = "primary", width: int | None = None, pady: int = 8, padx: int = 14, font_size: int = 9) -> tk.Button:
    palette = {
        "primary": (COLORS["primary"], COLORS["primary_hover"], "#FFFFFF"),
        "success": (COLORS["success"], "#059669", "#FFFFFF"),
        "danger": (COLORS["danger"], COLORS["danger_hover"], "#FFFFFF"),
        "warning": (COLORS["warning"], "#D97706", "#FFFFFF"),
        "secondary": ("#E2E8F0", "#CBD5E1", COLORS["text"]),
        "ghost": (COLORS["card"], "#F1F5F9", COLORS["text_secondary"]),
        "dark": (COLORS["sidebar_bg"], COLORS["sidebar_hover"], "#FFFFFF"),
    }
    bg, hover_bg, fg = palette.get(variant, palette["primary"])
    btn = tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=hover_bg, activeforeground=fg, disabledforeground="#94A3B8", relief="flat", bd=0, cursor="hand2", font=font(font_size, "bold"), padx=padx, pady=pady, highlightthickness=1 if variant == "ghost" else 0, highlightbackground=COLORS["border"])
    if width is not None:
        btn.configure(width=width)
    btn.bind("<Enter>", lambda _e: btn.configure(bg=hover_bg) if str(btn["state"]) != "disabled" else None)
    btn.bind("<Leave>", lambda _e: btn.configure(bg=bg) if str(btn["state"]) != "disabled" else None)
    return btn


def make_card(parent: tk.Widget, bg: str = COLORS["card"], border_color: str = COLORS["border"], padx: int = 16, pady: int = 14) -> tk.Frame:
    outer = tk.Frame(parent, bg=bg, highlightbackground=border_color, highlightthickness=1, bd=0)
    inner = tk.Frame(outer, bg=bg)
    inner.pack(fill="both", expand=True, padx=padx, pady=pady)
    outer.body = inner  # type: ignore[attr-defined]
    return outer


def make_kpi_card(parent: tk.Widget, title: str, value: str, subtitle: str, accent: str, icon_text: str = "●") -> tuple[tk.Frame, tk.Label, tk.Label]:
    card = tk.Frame(parent, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
    tk.Frame(card, bg=accent, width=5).pack(side="left", fill="y")
    content = tk.Frame(card, bg=COLORS["card"])
    content.pack(side="left", fill="both", expand=True, padx=14, pady=12)
    top = tk.Frame(content, bg=COLORS["card"]); top.pack(fill="x")
    tk.Label(top, text=title, bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(side="left")
    tk.Label(top, text=icon_text, bg=COLORS["card"], fg=accent, font=font(13, "bold")).pack(side="right")
    val_lbl = tk.Label(content, text=value, bg=COLORS["card"], fg=COLORS["text"], font=font(22, "bold")); val_lbl.pack(anchor="w", pady=(5, 1))
    sub_lbl = tk.Label(content, text=subtitle, bg=COLORS["card"], fg=COLORS["text_muted"], font=font(8)); sub_lbl.pack(anchor="w")
    return card, val_lbl, sub_lbl


def make_entry(parent: tk.Widget, textvariable: tk.StringVar | None = None, show: str = "", width: int | None = None, font_size: int = 10) -> tk.Entry:
    entry = tk.Entry(parent, textvariable=textvariable, show=show, bg="#FFFFFF", fg=COLORS["text"], insertbackground=COLORS["text"], relief="flat", bd=0, font=font(font_size), highlightthickness=1, highlightbackground=COLORS["border"], highlightcolor=COLORS["primary"])
    if width is not None:
        entry.configure(width=width)
    return entry


def make_labeled_entry(parent: tk.Widget, label_text: str, textvariable: tk.StringVar | None = None, show: str = "", pady: tuple[int, int] = (0, 8)) -> tk.Entry:
    wrap = tk.Frame(parent, bg=parent["bg"]); wrap.pack(fill="x", pady=pady)
    tk.Label(wrap, text=label_text, bg=parent["bg"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
    entry = make_entry(wrap, textvariable=textvariable, show=show); entry.pack(fill="x", ipady=6)
    return entry


def make_page_header(parent: tk.Widget, title: str, subtitle: str) -> tk.Frame:
    header = tk.Frame(parent, bg=COLORS["bg"]); header.pack(fill="x", padx=24, pady=(18, 12))
    left = tk.Frame(header, bg=COLORS["bg"]); left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=title, bg=COLORS["bg"], fg=COLORS["text"], font=font(19, "bold")).pack(anchor="w")
    tk.Label(left, text=subtitle, bg=COLORS["bg"], fg=COLORS["text_muted"], font=font(9)).pack(anchor="w", pady=(2, 0))
    actions = tk.Frame(header, bg=COLORS["bg"]); actions.pack(side="right", anchor="e")
    header.actions = actions  # type: ignore[attr-defined]
    return header


def make_scrollable_treeview(parent: tk.Widget, columns: list[tuple[str, str, int, str]], height: int = 12) -> tuple[tk.Frame, ttk.Treeview]:
    container = tk.Frame(parent, bg=COLORS["card"])
    tree = ttk.Treeview(container, columns=[c[0] for c in columns], show="headings", style="Modern.Treeview", height=height)
    for col_id, heading, width, anchor in columns:
        tree.heading(col_id, text=heading, anchor="center" if anchor == "center" else "w")
        tree.column(col_id, width=width, minwidth=50, anchor=anchor)
    vsb = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    tree.grid(row=0, column=0, sticky="nsew"); vsb.grid(row=0, column=1, sticky="ns"); hsb.grid(row=1, column=0, sticky="ew")
    container.grid_rowconfigure(0, weight=1); container.grid_columnconfigure(0, weight=1)
    tree.tag_configure("Present", foreground=COLORS["success_text"], background="#F0FDF4")
    tree.tag_configure("Late", foreground=COLORS["warning_text"], background="#FFFBEB")
    tree.tag_configure("Absent", foreground=COLORS["danger_text"], background="#FEF2F2")
    tree.tag_configure("even", background="#FFFFFF")
    tree.tag_configure("odd", background="#F8FAFC")
    return container, tree


def prompt_admin_password(parent: tk.Widget, title: str = "Admin Authorization") -> str | None:
    result: dict[str, str | None] = {"value": None}
    dlg = tk.Toplevel(parent); dlg.title(title); dlg.configure(bg=COLORS["card"]); dlg.resizable(False, False)
    dlg.transient(parent.winfo_toplevel()); dlg.grab_set(); dlg.geometry("370x200")
    body = tk.Frame(dlg, bg=COLORS["card"]); body.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(body, text="Authorization Required", bg=COLORS["card"], fg=COLORS["text"], font=font(13, "bold")).pack(anchor="w")
    tk.Label(body, text="Re-enter your password to authorize this change.", bg=COLORS["card"], fg=COLORS["text_muted"], font=font(9)).pack(anchor="w", pady=(3, 12))
    pw_var = tk.StringVar()
    e = make_entry(body, textvariable=pw_var, show="•"); e.pack(fill="x", ipady=6); e.focus_set()

    def confirm() -> None:
        result["value"] = pw_var.get(); dlg.destroy()

    btns = tk.Frame(body, bg=COLORS["card"]); btns.pack(fill="x", pady=(14, 0))
    make_button(btns, "Cancel", command=dlg.destroy, variant="secondary", pady=6).pack(side="right", padx=(8, 0))
    make_button(btns, "Authorize", command=confirm, variant="primary", pady=6).pack(side="right")
    dlg.bind("<Return>", lambda _e: confirm()); dlg.bind("<Escape>", lambda _e: dlg.destroy())
    dlg.wait_window()
    return result["value"]
