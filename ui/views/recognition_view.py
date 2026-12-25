"""Biometric Kiosk: Live Face Recognition with Check-In / Check-Out, Shift, Overtime & Auto-Fallback Camera."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from config.settings import DEFAULT_CAMERA_INDEX, DEFAULT_CHECKOUT_MIN_MINUTES, DEFAULT_CONFIRMATION_FRAMES, DEFAULT_LBPH_THRESHOLD
from database.repository import AttendanceRepository
from services.attendance_service import AttendanceEvent, AttendanceService
from services.camera_manager import CameraManager
from services.recognizer_service import FaceRecognizerService
from ui.theme import COLORS, font, make_button, make_card, make_page_header


class RecognitionView(tk.Frame):
    def __init__(self, parent: tk.Widget, repo: AttendanceRepository, recognizer: FaceRecognizerService, attendance_service: AttendanceService) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo; self.recognizer = recognizer; self.attendance_service = attendance_service
        self._camera: CameraManager | None = None; self._running = False; self._worker_thread: threading.Thread | None = None
        self._latest_frame: np.ndarray | None = None; self._frame_lock = threading.Lock(); self._photo_ref: ImageTk.PhotoImage | None = None
        self._after_id: str | None = None; self._open_poll_id: str | None = None; self._open_queue: queue.Queue = queue.Queue()
        self._pending_events: deque[AttendanceEvent] = deque(maxlen=40); self._events_lock = threading.Lock()
        self._session_in = 0; self._session_out = 0; self._liveness_enabled = False
        self._last_banner: tuple[str, str, str] = ("Kiosk Standby", "Choose mode and click 'Start Biometric Kiosk'.", "#1E293B")
        self._build_ui()

    def _build_ui(self) -> None:
        header = make_page_header(self, "Live Biometric Kiosk (Check-In / Check-Out)", "Automated shift-aware check-in, check-out with worked hours & overtime calculation.")
        tk.Label(header.actions, text="Mode:", bg=COLORS["bg"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(side="left", padx=(0, 5))  # type: ignore[attr-defined]
        self.mode_var = tk.StringVar(value="AUTO")
        ttk.Combobox(header.actions, textvariable=self.mode_var, values=["AUTO", "CHECK_IN", "CHECK_OUT"], state="readonly", width=11, style="Modern.TCombobox").pack(side="left", padx=(0, 10))  # type: ignore[attr-defined]
        self.btn_toggle = make_button(header.actions, "◉  Start Biometric Kiosk", command=self._toggle_stream, variant="success", pady=8, padx=16); self.btn_toggle.pack(side="left")  # type: ignore[attr-defined]

        self.banner = tk.Frame(self, bg="#1E293B", height=50); self.banner.pack(fill="x", padx=24, pady=(0, 12)); self.banner.pack_propagate(False)
        self.banner_title = tk.Label(self.banner, text="Kiosk Standby", bg="#1E293B", fg="#FFFFFF", font=font(11, "bold")); self.banner_title.pack(side="left", padx=(16, 10))
        self.banner_msg = tk.Label(self.banner, text="Choose mode and click 'Start Biometric Kiosk'.", bg="#1E293B", fg="#CBD5E1", font=font(9)); self.banner_msg.pack(side="left")
        self.banner_stat = tk.Label(self.banner, text="In: 0  |  Out: 0", bg="#1E293B", fg="#93C5FD", font=font(9, "bold")); self.banner_stat.pack(side="right", padx=16)

        body = tk.Frame(self, bg=COLORS["bg"]); body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=1); body.grid_columnconfigure(1, weight=0, minsize=340); body.grid_rowconfigure(0, weight=1)

        cam_card = make_card(body, bg=COLORS["dark_surface"], border_color="#334155", padx=12, pady=12); cam_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.video_label = tk.Label(cam_card.body, text="Biometric Kiosk Camera Offline\n\nTrain the LBPH model before launching live verification.", bg="#020617", fg="#94A3B8", font=font(12, "bold"), justify="center"); self.video_label.pack(fill="both", expand=True)  # type: ignore[attr-defined]

        fc = make_card(body, padx=14, pady=12); fc.grid(row=0, column=1, sticky="nsew")
        fb = fc.body  # type: ignore[attr-defined]
        tk.Label(fb, text="Live Verification Log", bg=COLORS["card"], fg=COLORS["text"], font=font(12, "bold")).pack(anchor="w", pady=(0, 3))
        self.model_info_var = tk.StringVar(value="Model: not loaded yet")
        tk.Label(fb, textvariable=self.model_info_var, bg=COLORS["card"], fg=COLORS["text_muted"], font=font(8)).pack(anchor="w", pady=(0, 8))
        self.feed_list = tk.Listbox(fb, bg="#F8FAFC", fg=COLORS["text"], font=font(9), relief="flat", highlightthickness=1, highlightbackground=COLORS["border"], activestyle="none"); self.feed_list.pack(fill="both", expand=True, pady=(0, 8))

        leg = tk.Frame(fb, bg="#F8FAFC", highlightbackground=COLORS["border"], highlightthickness=1); leg.pack(fill="x")
        for c, t in [(COLORS["success"], "Green = Check-In (On Time) / Check-Out"), (COLORS["warning"], "Amber = Late / Already Marked"), (COLORS["info"], "Blue = Verifying Identity"), (COLORS["danger"], "Red = Unknown / Inactive")]:
            row = tk.Frame(leg, bg="#F8FAFC"); row.pack(fill="x", padx=8, pady=2)
            tk.Label(row, text="●", bg="#F8FAFC", fg=c, font=font(10)).pack(side="left", padx=(0, 5))
            tk.Label(row, text=t, bg="#F8FAFC", fg=COLORS["text_secondary"], font=font(8)).pack(side="left")

    def refresh(self) -> None:
        thresh = float(self.repo.get_setting("lbph_threshold", str(DEFAULT_LBPH_THRESHOLD)))
        self.recognizer.threshold = thresh
        self.attendance_service.confirmation_frames = int(self.repo.get_setting("confirmation_frames", str(DEFAULT_CONFIRMATION_FRAMES)))
        self.attendance_service.cooldown_sec = float(self.repo.get_setting("recognition_cooldown_sec", "6"))
        self.attendance_service.checkout_min_minutes = float(self.repo.get_setting("checkout_min_minutes", str(DEFAULT_CHECKOUT_MIN_MINUTES)))
        self.attendance_service.sound_enabled = self.repo.get_setting("sound_enabled", "1") == "1"
        self._liveness_enabled = self.repo.get_setting("liveness_check", "0") == "1"
        self.model_info_var.set(f"Threshold: {thresh:.0f}  •  Liveness: {'ON' if self._liveness_enabled else 'OFF'}")

    def _toggle_stream(self) -> None:
        if self._running:
            self.stop_stream(); return
        self.refresh()
        ok_m, msg_m = self.recognizer.load_model()
        if not ok_m:
            messagebox.showerror("Model Not Ready", msg_m, parent=self); return
        cam_idx = int(self.repo.get_setting("camera_index", str(DEFAULT_CAMERA_INDEX)))
        pref_backend = self.repo.get_setting("camera_backend", "AUTO")
        self.btn_toggle.configure(state="disabled", text="Connecting...")
        self.video_label.configure(image="", text="Connecting to laptop webcam...\nPlease wait a moment.")

        def _open_kiosk_cam() -> None:
            try:
                cam = CameraManager(camera_index=cam_idx, preferred_backend=pref_backend)
                ok_c, msg_c = cam.open(auto_fallback=True)
                self._open_queue.put(("OPEN", cam, ok_c, msg_c, msg_m, cam_idx))
            except Exception as exc:
                self._open_queue.put(("ERR", str(exc)))

        threading.Thread(target=_open_kiosk_cam, daemon=True).start()
        self._poll_kiosk_open()

    def _poll_kiosk_open(self) -> None:
        if not self.winfo_exists():
            return
        try:
            item = self._open_queue.get_nowait()
        except queue.Empty:
            self._open_poll_id = self.after(60, self._poll_kiosk_open)
            return
        self._open_poll_id = None
        if item[0] == "OPEN":
            _, cam, ok_c, msg_c, msg_m, prev_idx = item
            self._on_kiosk_cam_ready(cam, ok_c, msg_c, msg_m, prev_idx)
        else:
            self.btn_toggle.configure(state="normal", text="◉  Start Biometric Kiosk", bg=COLORS["success"], fg="#FFFFFF")
            messagebox.showerror("Camera Error", item[1], parent=self)

    def _on_kiosk_cam_ready(self, cam: CameraManager, ok_c: bool, msg_c: str, msg_m: str, prev_idx: int) -> None:
        if not self.winfo_exists():
            cam.release()
            return
        self.btn_toggle.configure(state="normal")
        if not ok_c:
            self.btn_toggle.configure(text="◉  Start Biometric Kiosk", bg=COLORS["success"], fg="#FFFFFF")
            messagebox.showerror("Camera Access Error", msg_c, parent=self)
            return
        self._camera = cam
        if cam.camera_index != prev_idx:
            self.repo.set_setting("camera_index", str(cam.camera_index))

        self.recognizer.detector.reset_liveness(); self.attendance_service.reset_session()
        self._session_in = 0; self._session_out = 0; self.feed_list.delete(0, "end")
        self.model_info_var.set(f"{msg_m} • {msg_c}")
        self._running = True; self.btn_toggle.configure(text="■  Stop Kiosk", bg=COLORS["danger"], fg="#FFFFFF")
        self._set_banner("Kiosk Active", "Scanning employees...", COLORS["primary"])
        self._worker_thread = threading.Thread(target=self._loop, daemon=True); self._worker_thread.start()
        self._schedule_ui()

    def _loop(self) -> None:
        while self._running and self._camera is not None:
            frame = self._camera.read_frame(mirror=True)
            if frame is None:
                time.sleep(0.03); continue
            mode = self.mode_var.get()
            for res in self.recognizer.recognize_frame(frame):
                if res.is_known and res.user_id is not None:
                    if self._liveness_enabled:
                        x, y, w, h = res.bbox
                        roi_g = cv2.cvtColor(frame[max(0, y):y + h, max(0, x):x + w], cv2.COLOR_BGR2GRAY)
                        if roi_g.size > 0 and not self.recognizer.detector.check_liveness_motion(roi_g):
                            self.recognizer.draw_annotation(frame, res, "MOVE SLIGHTLY", (11, 158, 245)); continue
                    ev = self.attendance_service.process_recognized_person(res.user_id, res.full_name, res.confidence_pct, mode=mode)
                    if ev.outcome == "CHECK_IN":
                        cb = (129, 185, 16) if ev.status == "Present" else (11, 158, 245)
                        self.recognizer.draw_annotation(frame, res, f"CHECK-IN • {ev.status.upper()}", cb)
                        with self._events_lock: self._pending_events.append(ev)
                    elif ev.outcome == "CHECK_OUT":
                        self.recognizer.draw_annotation(frame, res, f"CHECK-OUT • {ev.worked_hours:.1f}h", (129, 185, 16))
                        with self._events_lock: self._pending_events.append(ev)
                    elif ev.outcome == "ALREADY_MARKED":
                        self.recognizer.draw_annotation(frame, res, "ALREADY MARKED", (11, 158, 245))
                        with self._events_lock: self._pending_events.append(ev)
                    elif ev.outcome == "CONFIRMING":
                        self.recognizer.draw_annotation(frame, res, "VERIFYING...", (233, 165, 14))
                    else:
                        self.recognizer.draw_annotation(frame, res, "INACTIVE / DENIED", (68, 68, 239))
                else:
                    self.recognizer.draw_annotation(frame, res, "UNREGISTERED", (68, 68, 239))
                    self._last_banner = ("Unknown Person", f"Unregistered face (distance {res.distance:.1f})", COLORS["danger"])
            with self._frame_lock:
                self._latest_frame = frame
            time.sleep(0.02)

    def _set_banner(self, t: str, m: str, c: str) -> None:
        self.banner.configure(bg=c); self.banner_title.configure(text=t, bg=c); self.banner_msg.configure(text=m, bg=c)
        self.banner_stat.configure(text=f"In: {self._session_in}  |  Out: {self._session_out}", bg=c)

    def _schedule_ui(self) -> None:
        if not self._running: return
        frame = None
        with self._frame_lock:
            if self._latest_frame is not None: frame = self._latest_frame.copy()
        if frame is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb); img.thumbnail((max(self.video_label.winfo_width(), 640), max(self.video_label.winfo_height(), 420)), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(image=img); self._photo_ref = photo; self.video_label.configure(image=photo, text="")
        while True:
            ev = None
            with self._events_lock:
                if self._pending_events: ev = self._pending_events.popleft()
            if ev is None: break
            if ev.outcome == "CHECK_IN":
                self._session_in += 1; self._last_banner = (f"✓ CHECK-IN ({ev.status})", f"{ev.name} ({ev.user_id}) — {ev.timestamp}", COLORS["success"] if ev.status == "Present" else "#D97706")
                self.feed_list.insert(0, f"[{ev.timestamp}] IN  ✓ {ev.name} ({ev.user_id}) — {ev.status}")
            elif ev.outcome == "CHECK_OUT":
                self._session_out += 1; self._last_banner = ("✓ CHECK-OUT", f"{ev.name} — {ev.worked_hours:.2f}h", COLORS["success"])
                self.feed_list.insert(0, f"[{ev.timestamp}] OUT ✓ {ev.name} ({ev.user_id}) — {ev.worked_hours:.2f}h")
            elif ev.outcome == "ALREADY_MARKED":
                self._last_banner = ("Already Recorded", f"{ev.name} — {ev.message}", "#D97706")
        self._set_banner(*self._last_banner)
        self._after_id = self.after(33, self._schedule_ui)

    def stop_stream(self) -> None:
        self._running = False
        if self._open_poll_id is not None:
            try: self.after_cancel(self._open_poll_id)
            except Exception: pass
            self._open_poll_id = None
        if self._after_id is not None:
            try: self.after_cancel(self._after_id)
            except Exception: pass
            self._after_id = None
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
        self._worker_thread = None
        if self._camera is not None:
            self._camera.release(); self._camera = None
        self.btn_toggle.configure(text="◉  Start Biometric Kiosk", bg=COLORS["success"], fg="#FFFFFF")
        self.video_label.configure(image="", text="Biometric Kiosk Camera Offline\n\nTrain the LBPH model before launching live verification.")
        self._set_banner("Kiosk Stopped", "Click 'Start Biometric Kiosk' to resume.", "#1E293B")

    def on_hide(self) -> None:
        self.stop_stream()
