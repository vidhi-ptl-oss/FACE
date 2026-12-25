# Project Documentation: VisionAttend Enterprise v2.1 (MNC Attendance System)

## 1. Abstract & Architecture Overview
VisionAttend Enterprise v2.1 is an MNC-grade desktop biometric workforce attendance system built with **Python, OpenCV (Haar Cascade + LBPH), NumPy, Tkinter, SQLite/MySQL, Pandas, Pillow, Matplotlib, OpenPyXL, ReportLab, and bcrypt**.

```mermaid
flowchart TB
    subgraph UI["Presentation Layer (Tkinter + RBAC Sidebar)"]
        L["Enterprise Sign-In"]
        D["Executive Dashboard"]
        E["Employees Directory"]
        C["Biometric Capture (Auto + Manual Snap)"]
        T["LBPH Model Training"]
        K["Attendance Kiosk (In/Out)"]
        R["Attendance Logs & Regularization"]
        LV["Leaves & WFH"]
        SH["Shifts & Holidays"]
        RP["Payroll Reports (CSV/Excel/PDF)"]
        ST["Settings, RBAC & Audit"]
    end

    subgraph Svc["Service Layer"]
        AU["AuthService (bcrypt + Lockout)"]
        CM["CameraManager (DSHOW + MSMF + Auto-Index)"]
        FD["FaceDetector (Laptop-Tuned Quality)"]
        DS["DatasetService"]
        MT["ModelTrainer (LBPH)"]
        RS["FaceRecognizerService"]
        AS["AttendanceService (Shifts + Hours + OT)"]
        RPS["ReportService"]
    end

    subgraph DB["Persistence Layer"]
        REP["AttendanceRepository"]
        SQL[("SQLite / MySQL 8+")]
        FS[("data/dataset, models, reports, backups, logs")]
    end

    L --> AU
    C --> CM & FD & DS
    T --> MT --> FS
    K --> CM & RS & AS
    R --> AS & AU
    RP --> RPS --> FS
    AU & AS & MT & RPS --> REP --> SQL
```

## 2. Database ER Diagram

```mermaid
erDiagram
    ADMINS {
        int admin_id PK
        varchar username UK
        varchar role
        varchar password_hash
        int failed_attempts
        varchar locked_until
    }
    SHIFTS {
        int shift_id PK
        varchar shift_name UK
        varchar start_time
        varchar end_time
        int grace_minutes
        double full_day_hours
        double half_day_hours
    }
    USERS {
        varchar user_id PK
        varchar full_name
        varchar email
        varchar department
        varchar course
        varchar branch
        int shift_id FK
        int is_active
    }
    ATTENDANCE {
        int attendance_id PK
        varchar user_id FK
        varchar date
        varchar check_in_time
        varchar check_out_time
        double worked_hours
        double overtime_hours
        varchar status
    }
    HOLIDAYS {
        int holiday_id PK
        varchar holiday_date UK
        varchar title
        varchar branch
    }
    LEAVE_REQUESTS {
        int leave_id PK
        varchar user_id FK
        varchar leave_type
        varchar start_date
        varchar end_date
        varchar status
    }
    SHIFTS ||--o{ USERS : assigns
    USERS ||--o{ ATTENDANCE : logs
    USERS ||--o{ LEAVE_REQUESTS : submits
```

## 3. v2.1 Laptop Webcam Reliability Fixes
- Added **DirectShow → MediaFoundation → Auto** backend cascade with auto-index fallback (`0, 1, 2`).
- Added **12-frame startup warmup** discarding blank/black frames.
- Eliminated per-frame SQLite queries inside the capture thread.
- Added safe `thread.join(timeout=1.5)` before `cap.release()` to prevent Windows teardown crashes.
- Tuned face detector (`min_size=(70,70)`, `scaleFactor=1.15`, `minNeighbors=4`, `min_sharpness=12.0`, `brightness 25–245`, `require_eyes=False` default).
- Added **Smart Auto-Fallback** (`>1.2s`) and **Manual Snap** button so Auto Capture never stalls at `0 / 40`.

## 4. Enterprise Scale-Out Roadmap (500+ Employees)
For large multi-gate corporate rollouts: replace LBPH with **ArcFace/InsightFace** embeddings + **FAISS/pgvector**, add passive CNN ISO 30107-3 anti-spoofing, deploy central **FastAPI + MySQL/PostgreSQL** with TLS, and integrate **Azure AD / OIDC SSO**.
