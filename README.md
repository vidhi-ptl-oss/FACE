# VisionAttend Enterprise v2.1 — MNC Workforce Attendance System

> **Updated with Laptop Webcam & Auto Capture Fixes!**

## Quick Start in VS Code
```powershell
cd C:\Users\ASUS\.gemini\antigravity\scratch\face_attendance_system
python main.py
```

### Bootstrap Super Admin Credentials
- **Username:** `admin`
- **Password:** `Admin@1234` *(Change immediately under **Settings & RBAC → Security & RBAC**)*

---

## Camera & Auto Capture Fixes Included (v2.1)
1. **Multi-Backend Auto Fallback:** Automatically tries `DirectShow` → `MediaFoundation` → `Auto` across camera indices `0`, `1`, `2` (`services/camera_manager.py`).
2. **Multi-Frame Warmup:** Drains up to 12 dark/blank startup frames before confirming stream health.
3. **Zero SQLite Calls in Camera Loop:** All capture settings are cached before starting the thread; `face_dataset_path` is saved once on pause/completion (`ui/views/capture_view.py`).
4. **Clean Thread Shutdown:** Joins worker thread before calling `cv2.VideoCapture.release()` to eliminate Windows OpenCV crashes.
5. **Laptop-Friendly Quality + Smart Fallback:** `require_eye_check` defaults to `OFF`, sharpness threshold relaxed to `12.0`, brightness relaxed to `25–245`, and if a face stays soft for `>1.2s` Auto Capture saves anyway so it **never gets stuck at `0 / 40`**.
6. **Manual Snap Button:** Click **📸 Snap One Manually** anytime as an instant fallback.

### If Windows Still Blocks Camera Access
1. Press `Win + I` → **Privacy & security → Camera** → turn ON **Camera access** and **Let desktop apps access your camera**.
2. Close **Zoom, Teams, Camera app, or browser tabs** using the webcam.
3. Press your laptop's camera Fn key / slide the physical shutter open.
4. Use **Settings & RBAC → System & Camera → Detect Cameras** to verify your working camera index.

---

## Run Tests
```powershell
python -m pytest -v tests/test_core.py
```
