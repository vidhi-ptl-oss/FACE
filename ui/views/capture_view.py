"""Bulletproof laptop-optimized Face Biometric Capture view (Auto Capture + Manual Snap + Zero DB Lag)."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageTk

from config.settings import CAPTURE_INTERVAL_MS, DEFAULT_CAMERA_INDEX, DEFAULT_SAMPLES_PER_USER
from database.repository import AttendanceRepository
from services.camera_manager import CameraManager
from services.dataset_service import DatasetService
from services.face_detector import FaceDetector
from ui.theme import COLORS, font, make_button, make_card, make_page_header


class CaptureView(tk.Frame):
    """Captures aligned grayscale face crops reliably on Windows laptops without stalling or locking."""

    def __init__(
        self,
        parent: tk.Widget,
        repo: AttendanceRepository,
        dataset_service: DatasetService,
        on_go_training: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self.repo = repo
        self.dataset_service = dataset_service
        self.on_go_training = on_go_training

        self._detector = FaceDetector()
        self._camera: CameraManager | None = None
        self._running = False
        self._capturing = False
        self._manual_snap_requested = False
        self._worker_thread: threading.Thread | None = None
        self._latest_frame: np.ndarray | None = None
        self._frame_lock = threading.Lock()
        self._photo_ref: ImageTk.PhotoImage | None = None
        self._after_id: str | None = None
        self._open_poll_id: str | None = None
        self._ui_queue: queue.Queue = queue.Queue()

        # Cached settings for background thread (ZERO SQLite calls inside video loop!)
        self._target_user_id: str = ""
        self._target_samples: int = DEFAULT_SAMPLES_PER_USER
        self._captured_count: int = 0
        self._next_sample_idx: int = 1
        self._last_capture_time: float = 0.0
        self._last_face_seen_time: float = 0.0
        self._strict_mode: bool = False
        self._require_eyes: bool = False
        self._quality_text: str = "Camera idle"
        self._user_choices: dict[str, str] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        header = make_page_header(
            self,
            title="Biometric Face Capture",
            subtitle="Laptop-optimized webcam capture with Auto Capture, smart fallback, and Manual Snap.",
        )
        make_button(header.actions, text="Next: Model Training →", command=self._go_training, variant="dark", pady=7, padx=14).pack(side="left")  # type: ignore[attr-defined]

        body = tk.Frame(self, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0, minsize=330)
        body.grid_rowconfigure(0, weight=1)

        # Left webcam preview
        cam_card = make_card(body, bg=COLORS["dark_surface"], border_color="#334155", padx=14, pady=14)
        cam_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        cb = cam_card.body  # type: ignore[attr-defined]

        self.video_label = tk.Label(
            cb,
            text="Webcam Preview Offline\n\nSelect an employee on the right and click 'Start Camera'.",
            bg="#020617",
            fg="#94A3B8",
            font=font(12, "bold"),
            justify="center",
        )
        self.video_label.pack(fill="both", expand=True)

        self.quality_var = tk.StringVar(value="Diagnostics: Camera idle")
        tk.Label(cb, textvariable=self.quality_var, bg=COLORS["dark_surface"], fg="#E2E8F0", font=font(9, "bold"), anchor="w").pack(
            fill="x", pady=(10, 0)
        )

        # Right controls
        ctrl_card = make_card(body, padx=18, pady=14)
        ctrl_card.grid(row=0, column=1, sticky="nsew")
        rc = ctrl_card.body  # type: ignore[attr-defined]

        tk.Label(rc, text="Capture Controls", bg=COLORS["card"], fg=COLORS["text"], font=font(13, "bold")).pack(anchor="w", pady=(0, 10))

        tk.Label(rc, text="Select Employee", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
        self.user_var = tk.StringVar()
        self.user_combo = ttk.Combobox(rc, textvariable=self.user_var, state="readonly", style="Modern.TCombobox")
        self.user_combo.pack(fill="x", pady=(0, 10))
        self.user_combo.bind("<<ComboboxSelected>>", lambda _e: self._update_selected_info())

        tk.Label(rc, text="Samples to Capture", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
        self.samples_var = tk.IntVar(value=DEFAULT_SAMPLES_PER_USER)
        tk.Spinbox(rc, from_=10, to=150, textvariable=self.samples_var, font=font(10), relief="flat", highlightthickness=1, highlightbackground=COLORS["border"]).pack(
            fill="x", ipady=5, pady=(0, 8)
        )

        # Laptop Camera Index + Backend picker
        cam_row = tk.Frame(rc, bg=COLORS["card"])
        cam_row.pack(fill="x", pady=(0, 8))
        c_left = tk.Frame(cam_row, bg=COLORS["card"])
        c_left.pack(side="left", fill="x", expand=True, padx=(0, 4))
        tk.Label(c_left, text="Camera #", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(8, "bold")).pack(anchor="w")
        self.cam_idx_var = tk.StringVar(value=str(DEFAULT_CAMERA_INDEX))
        ttk.Combobox(c_left, textvariable=self.cam_idx_var, values=["0", "1", "2", "3"], state="readonly", width=6, style="Modern.TCombobox").pack(fill="x")

        c_right = tk.Frame(cam_row, bg=COLORS["card"])
        c_right.pack(side="left", fill="x", expand=True, padx=(4, 0))
        tk.Label(c_right, text="Windows Driver", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(8, "bold")).pack(anchor="w")
        self.backend_var = tk.StringVar(value="AUTO")
        ttk.Combobox(c_right, textvariable=self.backend_var, values=["AUTO", "MSMF", "DSHOW"], state="readonly", width=10, style="Modern.TCombobox").pack(fill="x")

        self.strict_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            rc,
            text="Strict quality check (turn OFF for laptop webcams)",
            variable=self.strict_var,
            command=self._sync_strict_flag,
            bg=COLORS["card"],
            fg=COLORS["text_secondary"],
            activebackground=COLORS["card"],
            font=font(8),
        ).pack(anchor="w", pady=(0, 8))

        self.existing_var = tk.StringVar(value="Saved images: 0")
        tk.Label(rc, textvariable=self.existing_var, bg="#F8FAFC", fg=COLORS["text_secondary"], font=font(9, "bold"), padx=10, pady=7, highlightbackground=COLORS["border"], highlightthickness=1, anchor="w").pack(
            fill="x", pady=(0, 10)
        )

        tk.Label(rc, text="Progress", bg=COLORS["card"], fg=COLORS["text_secondary"], font=font(9, "bold")).pack(anchor="w", pady=(0, 3))
        self.progress = ttk.Progressbar(rc, orient="horizontal", mode="determinate", style="Success.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(0, 3))
        self.progress_lbl = tk.Label(rc, text="0 / 40 images", bg=COLORS["card"], fg=COLORS["text_muted"], font=font(9))
        self.progress_lbl.pack(anchor="w", pady=(0, 12))

        self.btn_cam = make_button(rc, "Start Camera", command=self._toggle_camera, variant="primary", pady=8)
        self.btn_cam.pack(fill="x", pady=(0, 6))

        self.btn_capture = make_button(rc, "●  Start Auto Capture", command=self._toggle_auto_capture, variant="success", pady=8)
        self.btn_capture.pack(fill="x", pady=(0, 6))
        self.btn_capture.configure(state="disabled")

        self.btn_snap = make_button(rc, "📸  Snap One Manually", command=self._request_manual_snap, variant="dark", pady=7)
        self.btn_snap.pack(fill="x", pady=(0, 6))
        self.btn_snap.configure(state="disabled")

        make_button(rc, "Clear Employee Samples", command=self._clear_samples, variant="danger", pady=7).pack(fill="x", pady=(0, 10))

        tips = tk.Frame(rc, bg="#EFF6FF", highlightbackground="#BFDBFE", highlightthickness=1)
        tips.pack(fill="x", side="bottom")
        tk.Label(
            tips,
            text=(
                "Laptop Webcam Fix Active ✓\n"
                "• Auto-tries DirectShow & MediaFoundation\n"
                "• Smart fallback never stalls at 0 / 40\n"
                "• Zero DB queries in camera thread (no lag)\n"
                "• Use 'Snap One' if lighting is very dim"
            ),
            bg="#EFF6FF",
            fg="#1E3A8A",
            font=font(8),
            justify="left",
            padx=10,
            pady=8,
        ).pack(anchor="w")

    def _sync_strict_flag(self) -> None:
        self._strict_mode = bool(self.strict_var.get())

    def refresh(self, preselect_user_id: str | None = None) -> None:
        users = self.repo.list_users(active_only=True)
        self._user_choices.clear()
        labels: list[str] = []
        selected = ""
        for u in users:
            lbl = f"{u['full_name']} ({u['user_id']})"
            self._user_choices[lbl] = u["user_id"]
            labels.append(lbl)
            if preselect_user_id and u["user_id"] == preselect_user_id:
                selected = lbl
        self.user_combo.configure(values=labels)
        if selected:
            self.user_var.set(selected)
        elif labels and self.user_var.get() not in labels:
            self.user_var.set(labels[0])
        elif not labels:
            self.user_var.set("")

        target_n = int(self.repo.get_setting("samples_per_user", str(DEFAULT_SAMPLES_PER_USER)))
        self.samples_var.set(target_n)
        self.cam_idx_var.set(self.repo.get_setting("camera_index", str(DEFAULT_CAMERA_INDEX)))
        self.backend_var.set(self.repo.get_setting("camera_backend", "AUTO"))
        self._require_eyes = self.repo.get_setting("require_eye_check", "0") == "1"
        self._update_selected_info()

    def _selected_uid(self) -> str:
        return self._user_choices.get(self.user_var.get(), "")

    def _update_selected_info(self) -> None:
        uid = self._selected_uid()
        if not uid:
            self.existing_var.set("No active employees onboarded yet.")
            return
        cnt = self.dataset_service.count_images(uid)
        self.existing_var.set(f"Saved images for {uid}: {cnt}")
        target = max(10, int(self.samples_var.get() or DEFAULT_SAMPLES_PER_USER))
        self.progress.configure(maximum=target, value=0)
        self.progress_lbl.configure(text=f"0 / {target} images")

    def _toggle_camera(self) -> None:
        if self._running:
            self.stop_camera()
            return

        cam_idx = int(self.cam_idx_var.get() or DEFAULT_CAMERA_INDEX)
        pref_backend = self.backend_var.get() or "AUTO"
        self._require_eyes = self.repo.get_setting("require_eye_check", "0") == "1"
        self._strict_mode = bool(self.strict_var.get())

        # Open camera in a BACKGROUND thread using a thread-safe Queue (ZERO Tk calls off main thread!)
        self.btn_cam.configure(state="disabled", text="Connecting...")
        self.video_label.configure(image="", text="Connecting to laptop webcam...\nPlease wait a moment.")
        self.quality_var.set("Diagnostics: Opening webcam in background...")
        while not self._ui_queue.empty():
            try:
                self._ui_queue.get_nowait()
            except queue.Empty:
                break

        def _open_worker() -> None:
            try:
                cam = CameraManager(camera_index=cam_idx, preferred_backend=pref_backend)
                ok, msg = cam.open(auto_fallback=(pref_backend == "AUTO"))
                self._ui_queue.put(("OPEN_RESULT", cam, ok, msg, pref_backend))
            except Exception as exc:
                self._ui_queue.put(("OPEN_ERROR", str(exc)))

        threading.Thread(target=_open_worker, daemon=True).start()
        self._poll_open_queue()

    def _poll_open_queue(self) -> None:
        if not self.winfo_exists():
            return
        try:
            item = self._ui_queue.get_nowait()
        except queue.Empty:
            self._open_poll_id = self.after(60, self._poll_open_queue)
            return

        self._open_poll_id = None
        if item[0] == "OPEN_RESULT":
            _, cam, ok, msg, pref_backend = item
            self._on_camera_open_result(cam, ok, msg, pref_backend)
        elif item[0] == "OPEN_ERROR":
            self.btn_cam.configure(state="normal", text="Start Camera", bg=COLORS["primary"], fg="#FFFFFF")
            self.video_label.configure(image="", text="Webcam error.\nPlease retry.")
            messagebox.showerror("Camera Error", item[1], parent=self)

    def _on_camera_open_result(self, cam: CameraManager, ok: bool, msg: str, pref_backend: str) -> None:
        # Guard if user switched tabs while camera was opening
        if not self.winfo_exists():
            cam.release()
            return

        self.btn_cam.configure(state="normal")
        if not ok:
            self.btn_cam.configure(text="Start Camera", bg=COLORS["primary"], fg="#FFFFFF")
            self.video_label.configure(image="", text="Webcam Preview Offline\n\nCheck shutter / F10 key / privacy settings.")
            self.quality_var.set("Diagnostics: Unable to open webcam.")
            messagebox.showerror("Camera Access Error", msg, parent=self)
            return

        self._camera = cam
        self.repo.set_setting("camera_index", str(cam.camera_index))
        self.cam_idx_var.set(str(cam.camera_index))
        if pref_backend != "AUTO":
            self.repo.set_setting("camera_backend", pref_backend)

        self._running = True
        self.btn_cam.configure(text="Stop Camera", bg=COLORS["secondary"], fg=COLORS["text"])
        self.btn_capture.configure(state="normal", text="●  Start Auto Capture", bg=COLORS["success"], fg="#FFFFFF")
        self.btn_snap.configure(state="normal")
        self._quality_text = msg

        self._worker_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._worker_thread.start()
        self._schedule_ui_refresh()

    def _toggle_auto_capture(self) -> None:
        if self._capturing:
            self._capturing = False
            self._flush_dataset_path()
            self.btn_capture.configure(text="●  Start Auto Capture", bg=COLORS["success"], fg="#FFFFFF")
            self._quality_text = f"Paused at {self._captured_count}/{self._target_samples}"
            return

        uid = self._selected_uid()
        if not uid:
            messagebox.showwarning("Select Employee", "Please select an employee first.", parent=self)
            return
        if not self._running:
            messagebox.showwarning("Camera Off", "Start the camera first.", parent=self)
            return

        self._target_user_id = uid
        self._target_samples = max(10, min(150, int(self.samples_var.get() or DEFAULT_SAMPLES_PER_USER)))
        self._captured_count = 0
        self._next_sample_idx = self.dataset_service.count_images(uid) + 1
        self._last_capture_time = 0.0
        self._last_face_seen_time = time.monotonic()
        self.progress.configure(maximum=self._target_samples, value=0)
        self._capturing = True
        self.btn_capture.configure(text="⏸  Pause Auto Capture", bg=COLORS["warning"], fg="#FFFFFF")
        self._quality_text = f"Auto-capturing for {uid}..."

    def _request_manual_snap(self) -> None:
        uid = self._selected_uid()
        if not uid:
            messagebox.showwarning("Select Employee", "Please select an employee first.", parent=self)
            return
        if not self._target_user_id or self._target_user_id != uid:
            self._target_user_id = uid
            self._target_samples = max(10, min(150, int(self.samples_var.get() or DEFAULT_SAMPLES_PER_USER)))
            self._next_sample_idx = self.dataset_service.count_images(uid) + 1
        self._manual_snap_requested = True

    def _flush_dataset_path(self) -> None:
        if self._target_user_id:
            try:
                folder = str(self.dataset_service.get_user_dir(self._target_user_id))
                self.repo.update_user_dataset_path(self._target_user_id, folder)
            except Exception:
                pass

    def _clear_samples(self) -> None:
        uid = self._selected_uid()
        if not uid:
            return
        if messagebox.askyesno("Clear Dataset", f"Delete all captured face images for {uid}?", parent=self):
            removed = self.dataset_service.clear_user_dataset(uid)
            self._next_sample_idx = 1
            self._update_selected_info()
            messagebox.showinfo("Cleared", f"Removed {removed} image(s) for {uid}.", parent=self)

    def _capture_loop(self) -> None:
        while self._running and self._camera is not None:
            frame = self._camera.read_frame(mirror=True)
            if frame is None:
                if self._camera.consecutive_failures > 40:
                    self._quality_text = "Camera stream lost — try stopping & restarting camera."
                time.sleep(0.03)
                continue

            boxes, gray = self._detector.detect_faces(frame)
            frame_mean = float(np.mean(gray))
            if frame_mean <= 4.0:
                status_msg = (
                    f"[{self._camera.active_backend} #{self._camera.camera_index}] "
                    "BLACK FRAME (bright=0) — Press F10 / Fn+F10 or slide privacy shutter open!"
                )
                # Paint helpful reminder directly onto the black frame so user sees it instantly
                cv2.putText(frame, "CAMERA IS SENDING BLACK IMAGE (BRIGHTNESS = 0)", (24, 210), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (68, 68, 239), 2, cv2.LINE_AA)
                cv2.putText(frame, "1. Press F10 or Fn+F10 on your ASUS laptop", (24, 250), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
                cv2.putText(frame, "2. Slide camera shutter switch above screen OPEN", (24, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
                cv2.putText(frame, "3. Check MyASUS / Windows Camera Privacy = ON", (24, 310), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
            else:
                status_msg = (
                    f"[{self._camera.active_backend} #{self._camera.camera_index}] "
                    f"Bright={frame_mean:.0f} | No face detected — face the laptop camera"
                )

            if boxes:
                bbox = boxes[0]
                x, y, w, h = bbox
                roi = self._detector.extract_face_roi(gray, bbox)
                quality = self._detector.assess_quality(roi, require_eyes=self._require_eyes, strict=self._strict_mode)
                color = (16, 185, 129) if quality.is_acceptable else (11, 158, 245)
                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                cv2.putText(frame, quality.message, (x, max(22, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2, cv2.LINE_AA)

                diag = f"Face OK | Bright {quality.brightness:.0f} | Sharp {quality.sharpness:.0f} | {quality.message}"
                status_msg = diag

                now = time.monotonic()
                if self._manual_snap_requested and self._target_user_id:
                    self._manual_snap_requested = False
                    self._save_one(roi)
                    status_msg = f"Manual snap saved! (#{self._next_sample_idx - 1})"
                elif self._capturing and self._target_user_id:
                    elapsed_ms = (now - self._last_capture_time) * 1000.0
                    # Smart fallback: if quality stays soft for >1.2s in non-strict mode, still save so laptop never stalls at 0!
                    fallback_allow = (not self._strict_mode) and ((now - self._last_face_seen_time) > 1.2)
                    if elapsed_ms >= CAPTURE_INTERVAL_MS and (quality.is_acceptable or fallback_allow):
                        self._save_one(roi)
                        self._last_capture_time = now
                        self._last_face_seen_time = now
                        status_msg = f"Saved {self._captured_count}/{self._target_samples} | Bright {quality.brightness:.0f} | Sharp {quality.sharpness:.0f}"
                        if self._captured_count >= self._target_samples:
                            self._capturing = False
                            self._ui_queue.put(("CAPTURE_COMPLETE",))
            elif self._manual_snap_requested:
                self._manual_snap_requested = False
                status_msg = "Manual snap skipped — no face detected in frame."

            self._quality_text = status_msg
            with self._frame_lock:
                self._latest_frame = frame
            time.sleep(0.02)

    def _save_one(self, roi: np.ndarray) -> None:
        try:
            self.dataset_service.save_face_sample(self._target_user_id, roi, self._next_sample_idx)
            self._next_sample_idx += 1
            if self._capturing:
                self._captured_count += 1
        except OSError as exc:
            self._quality_text = f"Disk write error: {exc}"

    def _on_capture_complete(self) -> None:
        self._flush_dataset_path()
        self.btn_capture.configure(text="●  Start Auto Capture", bg=COLORS["success"], fg="#FFFFFF")
        self._update_selected_info()
        self.progress.configure(value=self._target_samples)
        self.progress_lbl.configure(text=f"{self._target_samples} / {self._target_samples} images (Complete)")
        messagebox.showinfo(
            "Capture Complete",
            f"Captured {self._captured_count} biometric samples for {self._target_user_id}.\n\n"
            "Click 'Next: Model Training →' to train the LBPH model.",
            parent=self,
        )

    def _schedule_ui_refresh(self) -> None:
        if not self._running:
            return
        frame = None
        with self._frame_lock:
            if self._latest_frame is not None:
                frame = self._latest_frame.copy()
        if frame is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            tw = max(self.video_label.winfo_width(), 640)
            th = max(self.video_label.winfo_height(), 400)
            img = Image.fromarray(rgb)
            img.thumbnail((tw, th), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(image=img)
            self._photo_ref = photo
            self.video_label.configure(image=photo, text="")

        self.quality_var.set(f"Diagnostics: {self._quality_text}")
        if self._capturing:
            self.progress.configure(value=self._captured_count)
            self.progress_lbl.configure(text=f"{self._captured_count} / {self._target_samples} images")
        # Drain completion events on the main thread safely
        while True:
            try:
                ev = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            if ev[0] == "CAPTURE_COMPLETE":
                self._on_capture_complete()
        self._after_id = self.after(33, self._schedule_ui_refresh)

    def stop_camera(self) -> None:
        was_capturing = self._capturing
        self._capturing = False
        self._running = False
        if self._open_poll_id is not None:
            try:
                self.after_cancel(self._open_poll_id)
            except Exception:
                pass
            self._open_poll_id = None
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        # Join worker thread BEFORE releasing camera to avoid Windows OpenCV crash
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
        self._worker_thread = None
        if self._camera is not None:
            self._camera.release()
            self._camera = None
        if was_capturing:
            self._flush_dataset_path()
        self.btn_cam.configure(text="Start Camera", bg=COLORS["primary"], fg="#FFFFFF")
        self.btn_capture.configure(text="●  Start Auto Capture", bg=COLORS["success"], fg="#FFFFFF", state="disabled")
        self.btn_snap.configure(state="disabled")
        self.video_label.configure(image="", text="Webcam Preview Offline\n\nSelect an employee on the right and click 'Start Camera'.")
        self.quality_var.set("Diagnostics: Camera stopped")

    def on_hide(self) -> None:
        self.stop_camera()

    def _go_training(self) -> None:
        self.stop_camera()
        self.on_go_training()
