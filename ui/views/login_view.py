"""Corporate Enterprise Sign-In view."""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from config.settings import APP_NAME, APP_SHORT_NAME, APP_VERSION
from services.auth_service import AuthService
from ui.theme import COLORS, font, make_button, make_entry


class LoginView(tk.Frame):
    def __init__(self, parent: tk.Widget, auth_service: AuthService, on_login_success: Callable[[dict], None], institution_name: str = "GlobalTech Solutions Pvt. Ltd.") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.auth_service = auth_service
        self.on_login_success = on_login_success
        self.institution_name = institution_name
        self._show_pw = False
        self._build_ui()

    def _build_ui(self) -> None:
        left = tk.Frame(self, bg=COLORS["sidebar_bg"], width=460)
        left.pack(side="left", fill="both"); left.pack_propagate(False)
        bw = tk.Frame(left, bg=COLORS["sidebar_bg"]); bw.pack(expand=True, fill="both", padx=46, pady=48)

        badge = tk.Canvas(bw, width=64, height=64, bg=COLORS["sidebar_bg"], highlightthickness=0)
        badge.create_oval(2, 2, 62, 62, fill=COLORS["primary"], outline="")
        badge.create_rectangle(19, 19, 45, 45, outline="#FFFFFF", width=2)
        badge.create_oval(25, 25, 29, 29, fill="#FFFFFF", outline="")
        badge.create_oval(35, 25, 39, 29, fill="#FFFFFF", outline="")
        badge.create_arc(24, 30, 40, 41, start=200, extent=140, style="arc", outline="#FFFFFF", width=2)
        badge.pack(anchor="w", pady=(26, 22))

        tk.Label(bw, text=APP_SHORT_NAME, bg=COLORS["sidebar_bg"], fg="#FFFFFF", font=font(24, "bold")).pack(anchor="w")
        tk.Label(bw, text=APP_NAME, bg=COLORS["sidebar_bg"], fg="#93C5FD", font=font(10, "bold"), wraplength=360, justify="left").pack(anchor="w", pady=(4, 20))
        tk.Label(bw, text="Enterprise workforce attendance platform with laptop-optimized biometric capture, multi-shift overtime tracking, leave/holiday governance, RBAC security, and payroll reporting.", bg=COLORS["sidebar_bg"], fg="#94A3B8", font=font(10), wraplength=360, justify="left").pack(anchor="w", pady=(0, 26))

        for line in [
            "●   Auto-fallback webcam engine (DirectShow + MSMF)",
            "●   Fast Auto Capture + Manual Snap (no camera lag)",
            "●   Multi-branch, shifts, grace periods & overtime",
            "●   RBAC (Super Admin / HR Admin / Manager)",
            "●   bcrypt hashing, 5-attempt lockout & audit logs",
        ]:
            tk.Label(bw, text=line, bg=COLORS["sidebar_bg"], fg="#CBD5E1", font=font(9), anchor="w").pack(fill="x", pady=4)
        tk.Label(bw, text=f"{self.institution_name}  •  v{APP_VERSION}", bg=COLORS["sidebar_bg"], fg=COLORS["sidebar_muted"], font=font(9)).pack(side="bottom", anchor="w")

        right = tk.Frame(self, bg=COLORS["bg"]); right.pack(side="right", fill="both", expand=True)
        card = tk.Frame(right, bg=COLORS["card"], highlightbackground=COLORS["border"], highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center", width=420)
        inner = tk.Frame(card, bg=COLORS["card"]); inner.pack(fill="both", expand=True, padx=38, pady=40)

        tk.Label(inner, text="Enterprise Sign In", bg=COLORS["card"], fg=COLORS["text"], font=font(21, "bold")).pack(anchor="w")
        tk.Label(inner, text="Authorized HR, Management, and IT personnel only.", bg=COLORS["card"], fg=COLORS["text_muted"], font=font(9)).pack(anchor="w", pady=(4, 22))

        tk.Label(inner, text="Corporate Username", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 4))
        self.username_var = tk.StringVar()
        self.username_entry = make_entry(inner, textvariable=self.username_var, font_size=11)
        self.username_entry.pack(fill="x", ipady=8, pady=(0, 14)); self.username_entry.focus_set()

        pw_row = tk.Frame(inner, bg=COLORS["card"]); pw_row.pack(fill="x", pady=(0, 4))
        tk.Label(pw_row, text="Password", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(side="left")
        self.toggle_btn = tk.Label(pw_row, text="Show", bg=COLORS["card"], fg=COLORS["primary"], font=font(9, "bold"), cursor="hand2")
        self.toggle_btn.pack(side="right"); self.toggle_btn.bind("<Button-1>", self._toggle_password)

        self.password_var = tk.StringVar()
        self.password_entry = make_entry(inner, textvariable=self.password_var, show="•", font_size=11)
        self.password_entry.pack(fill="x", ipady=8, pady=(0, 12))

        self.error_var = tk.StringVar(value="")
        tk.Label(inner, textvariable=self.error_var, bg=COLORS["card"], fg=COLORS["danger"], font=font(9, "bold"), wraplength=340, justify="left").pack(anchor="w", pady=(0, 14))
        make_button(inner, text="Sign In Securely", command=self._handle_login, variant="primary", pady=11, font_size=11).pack(fill="x")

        sec_box = tk.Frame(inner, bg="#F8FAFC", highlightbackground=COLORS["border"], highlightthickness=1); sec_box.pack(fill="x", pady=(20, 0))
        tk.Label(sec_box, text="🔒  Accounts lock 15 min after 5 failed attempts.\nAll HR & auth actions are recorded in the audit log.", bg="#F8FAFC", fg=COLORS["text_muted"], font=font(8), justify="center").pack(pady=9)

        self.username_entry.bind("<Return>", lambda _e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda _e: self._handle_login())

    def _toggle_password(self, _e=None) -> None:
        self._show_pw = not self._show_pw
        self.password_entry.configure(show="" if self._show_pw else "•")
        self.toggle_btn.configure(text="Hide" if self._show_pw else "Show")

    def _handle_login(self) -> None:
        ok, msg, admin = self.auth_service.authenticate(self.username_var.get().strip(), self.password_var.get())
        if not ok or admin is None:
            self.error_var.set(msg); self.password_var.set(""); self.password_entry.focus_set(); return
        self.on_login_success(admin)
