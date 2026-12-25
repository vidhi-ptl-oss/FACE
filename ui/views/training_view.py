"""LBPH Face Recognition Model Training view."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from database.repository import AttendanceRepository
from services.dataset_service import DatasetService
from services.model_trainer import ModelTrainer, TrainingResult
from ui.theme import COLORS, font, make_button, make_card, make_kpi_card, make_page_header, make_scrollable_treeview


class TrainingView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, dataset_service: DatasetService, trainer: ModelTrainer, on_go_recognition: Callable[[], None], admin_username: str = "admin") -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.dataset_service = dataset_service; self.trainer = trainer
        self.on_go_recognition = on_go_recognition; self.admin_username = admin_username; self._training = False
        self._train_queue: queue.Queue = queue.Queue()
        self._build_ui(); self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Model Training (LBPH)", "Train or refresh the recognition model using captured biometric datasets.")
        make_button(header.actions, "Next: Attendance Kiosk →", command=self.on_go_recognition, variant="dark", pady=7, padx=14).pack(side="left")  # type: ignore[attr-defined]

        kpis = tk.Frame(self, bg=COLORS["bg"]); kpis.pack(fill="x", padx=24, pady=(0, 12))
        for i in range(4): kpis.grid_columnconfigure(i, weight=1, uniform="tkpi")
        c1, self.val_users, _ = make_kpi_card(kpis, "Employees Trained", "0", "In active model", COLORS["primary"], "👤"); c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        c2, self.val_images, _ = make_kpi_card(kpis, "Images Trained", "0", "Face crops", COLORS["success"], "▣"); c2.grid(row=0, column=1, sticky="nsew", padx=4)
        c3, self.val_duration, _ = make_kpi_card(kpis, "Duration", "—", "Training time", COLORS["warning"], "⏱"); c3.grid(row=0, column=2, sticky="nsew", padx=4)
        c4, self.val_status, self.sub_status = make_kpi_card(kpis, "Model Status", "Untrained", "No model yet", COLORS["danger"], "●"); c4.grid(row=0, column=3, sticky="nsew", padx=(8, 0))

        body = tk.Frame(self, bg=COLORS["bg"]); body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=1); body.grid_columnconfigure(1, weight=1); body.grid_rowconfigure(0, weight=1)

        lc = make_card(body, padx=14, pady=12); lc.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        lh = tk.Frame(lc.body, bg=COLORS["card"]); lh.pack(fill="x", pady=(0, 6))  # type: ignore[attr-defined]
        tk.Label(lh, text="Dataset Readiness", bg=COLORS["card"], fg=COLORS["text"], font=font(12, "bold")).pack(side="left")
        make_button(lh, "↻ Refresh", command=self.refresh, variant="secondary", pady=4, padx=10, font_size=9).pack(side="right")
        tw, self.tree = make_scrollable_treeview(lc.body, [("user_id", "Emp ID", 100, "center"), ("name", "Employee", 170, "w"), ("images", "Samples", 80, "center"), ("ready", "Status", 95, "center")], height=13); tw.pack(fill="both", expand=True)  # type: ignore[attr-defined]

        rc = make_card(body, padx=14, pady=12); rc.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        rb = rc.body  # type: ignore[attr-defined]
        tk.Label(rb, text="Training Control", bg=COLORS["card"], fg=COLORS["text"], font=font(12, "bold")).pack(anchor="w", pady=(0, 8))
        self.btn_train = make_button(rb, "⚡  Start LBPH Model Training", command=self._start_training, variant="primary", pady=10, font_size=11); self.btn_train.pack(fill="x", pady=(0, 12))
        self.progress = ttk.Progressbar(rb, orient="horizontal", mode="determinate", maximum=100, style="Modern.Horizontal.TProgressbar"); self.progress.pack(fill="x", pady=(0, 4))
        self.progress_var = tk.StringVar(value="Idle — ready to train.")
        tk.Label(rb, textvariable=self.progress_var, bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 10))
        self.log_text = tk.Text(rb, bg="#0F172A", fg="#E2E8F0", font=("Consolas", 9), relief="flat", wrap="word", height=12, padx=10, pady=10, state="disabled"); self.log_text.pack(fill="both", expand=True)

    def refresh(self) -> None:
        meta = self.trainer.load_metadata()
        if meta:
            self.val_users.configure(text=str(meta.get("users_trained", 0))); self.val_images.configure(text=str(meta.get("images_trained", 0)))
            self.val_duration.configure(text=f"{meta.get('duration_sec', 0)}s"); self.val_status.configure(text="Ready"); self.sub_status.configure(text=meta.get("trained_at", ""))
        for i in self.tree.get_children(): self.tree.delete(i)
        for u in self.repo.list_users(active_only=True):
            cnt = self.dataset_service.count_images(u["user_id"])
            st, tag = ("Ready", "Present") if cnt >= 10 else (("Low Samples", "Late") if cnt > 0 else ("No Data", "Absent"))
            self.tree.insert("", "end", values=(u["user_id"], u["full_name"], cnt, st), tags=(tag,))

    def _log(self, msg: str) -> None:
        self.log_text.configure(state="normal"); self.log_text.insert("end", f"> {msg}\n"); self.log_text.see("end"); self.log_text.configure(state="disabled")

    def _start_training(self) -> None:
        if self._training: return
        self._training = True; self.btn_train.configure(state="disabled", text="Training...")
        self.progress.configure(value=0)
        self.log_text.configure(state="normal"); self.log_text.delete("1.0", "end"); self.log_text.configure(state="disabled")

        def worker() -> None:
            res = self.trainer.train(progress_cb=lambda p, m: self._train_queue.put(("PROG", p, m)))
            self._train_queue.put(("DONE", res))

        threading.Thread(target=worker, daemon=True).start()
        self._poll_train_queue()

    def _poll_train_queue(self) -> None:
        if not self.winfo_exists():
            return
        done_res = None
        while True:
            try:
                item = self._train_queue.get_nowait()
            except queue.Empty:
                break
            if item[0] == "PROG":
                self.progress.configure(value=item[1])
                self.progress_var.set(item[2])
                self._log(item[2])
            elif item[0] == "DONE":
                done_res = item[1]
        if done_res is not None:
            self._done(done_res)
        elif self._training:
            self.after(60, self._poll_train_queue)

    def _done(self, r: TrainingResult) -> None:
        self._training = False; self.btn_train.configure(state="normal", text="⚡  Start LBPH Model Training")
        if r.success:
            self.progress.configure(value=100); self.progress_var.set("Training complete!"); self._log(f"SUCCESS: {r.users_trained} emp, {r.images_trained} imgs in {r.duration_sec}s.")
            self.repo.log_audit(self.admin_username, "TRAIN_MODEL", f"{r.users_trained} emp / {r.images_trained} imgs", entity="models")
            self.refresh(); messagebox.showinfo("Training Complete", r.message, parent=self)
        else:
            self.progress_var.set(r.message); self._log(f"ERROR: {r.message}"); messagebox.showerror("Training Failed", r.message, parent=self)
