"""Quick standalone laptop webcam diagnostic & live preview tool.

Run directly in VS Code / PowerShell:
    python test_webcam.py

Press 'Q' or 'ESC' to close the preview window.
"""

from __future__ import annotations

import platform
import time

import cv2
import numpy as np


def main() -> None:
    print(f"OS: {platform.system()} {platform.release()} | OpenCV: {cv2.__version__}")
    backends = (
        [(cv2.CAP_MSMF, "MediaFoundation (MSMF)"), (cv2.CAP_DSHOW, "DirectShow (DSHOW)")]
        if platform.system() == "Windows"
        else [(cv2.CAP_ANY, "Auto")]
    )

    working = None
    for idx in (0, 1, 2):
        for bid, bname in backends:
            cap = cv2.VideoCapture(idx, bid)
            if not cap.isOpened():
                cap.release()
                print(f"  [SKIP] Camera #{idx} via {bname}: could not open")
                continue

            best_mean, best_std, best_frame = 0.0, 0.0, None
            for _ in range(15):
                ok, frame = cap.read()
                if ok and frame is not None and frame.size > 0:
                    m = float(np.mean(frame))
                    s = float(np.std(frame))
                    if m > best_mean:
                        best_mean, best_std, best_frame = m, s, frame
                    if m > 4.0 and s > 1.5:
                        break
                time.sleep(0.06)

            if best_frame is not None and best_mean > 4.0 and best_std > 1.5:
                print(f"  [OK]   Camera #{idx} via {bname}: brightness={best_mean:.1f}, std={best_std:.1f}, size={best_frame.shape[1]}x{best_frame.shape[0]}")
                if working is None:
                    working = (cap, idx, bname)
                    continue
            elif best_frame is not None:
                print(f"  [DARK] Camera #{idx} via {bname}: BLACK/FLAT frame (brightness={best_mean:.1f}, std={best_std:.1f}) — check shutter/Fn key!")
            else:
                print(f"  [FAIL] Camera #{idx} via {bname}: opened but returned no frames")
            cap.release()

    if working is None:
        print("\nNo bright laptop webcam feed found. Checklist:")
        print("  1. Close Zoom, Teams, Camera app, and browser tabs.")
        print("  2. Win+I -> Privacy & security -> Camera -> allow desktop apps.")
        print("  3. Open physical shutter / press Fn camera toggle key.")
        return

    cap, idx, bname = working
    print(f"\nOpening live preview: Camera #{idx} via {bname}. Press Q or ESC to quit.")
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            print("Lost frame!")
            break
        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, 1.15, 4, minSize=(70, 70))
        for (x, y, w, h) in faces:
            cv2.rectangle(frame, (x, y), (x + w, y + h), (16, 185, 129), 2)
        mean_b = float(np.mean(gray))
        cv2.putText(
            frame,
            f"Cam #{idx} ({bname}) | Bright={mean_b:.0f} | Faces={len(faces)} | Q=Quit",
            (12, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            (0, 255, 0) if faces is not None and len(faces) > 0 else (0, 200, 255),
            2,
        )
        cv2.imshow("VisionAttend Laptop Webcam Test", frame)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q"), 27):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
