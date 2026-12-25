"""Enterprise database schema, indexing, shifts, holidays, leaves, and RBAC seeding."""

from __future__ import annotations

from datetime import datetime

from config.settings import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_ROLE,
    DEFAULT_ADMIN_USERNAME,
    DEFAULT_APP_SETTINGS,
    DEFAULT_SHIFTS,
)
from database.connection import DatabaseManager
from utils.logger import get_logger

logger = get_logger("database.schema")

SQLITE_DDL_STATEMENTS: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS admins (
        admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL DEFAULT 'System Administrator',
        email TEXT DEFAULT '',
        role TEXT NOT NULL DEFAULT 'HR_ADMIN',
        password_hash TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        failed_attempts INTEGER NOT NULL DEFAULT 0,
        locked_until TEXT DEFAULT '',
        last_login TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS shifts (
        shift_id INTEGER PRIMARY KEY AUTOINCREMENT,
        shift_name TEXT NOT NULL UNIQUE,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        grace_minutes INTEGER NOT NULL DEFAULT 15,
        full_day_hours REAL NOT NULL DEFAULT 8.0,
        half_day_hours REAL NOT NULL DEFAULT 4.0,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        user_id TEXT PRIMARY KEY,
        full_name TEXT NOT NULL,
        email TEXT DEFAULT '',
        department TEXT NOT NULL,
        course TEXT NOT NULL,
        branch TEXT NOT NULL DEFAULT 'Ahmedabad HQ',
        shift_id INTEGER,
        contact_number TEXT DEFAULT '',
        date_of_joining TEXT DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 1,
        face_dataset_path TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (shift_id) REFERENCES shifts(shift_id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS attendance (
        attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        branch TEXT DEFAULT '',
        shift_name TEXT DEFAULT '',
        date TEXT NOT NULL,
        check_in_time TEXT NOT NULL,
        check_out_time TEXT DEFAULT '',
        worked_hours REAL DEFAULT 0.0,
        overtime_hours REAL DEFAULT 0.0,
        status TEXT NOT NULL DEFAULT 'Present',
        confidence REAL DEFAULT 0.0,
        source TEXT NOT NULL DEFAULT 'Biometric-LBPH',
        notes TEXT DEFAULT '',
        UNIQUE(user_id, date),
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS holidays (
        holiday_id INTEGER PRIMARY KEY AUTOINCREMENT,
        holiday_date TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL,
        branch TEXT NOT NULL DEFAULT 'All Branches',
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS leave_requests (
        leave_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        leave_type TEXT NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        reason TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'Pending',
        approved_by TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        setting_key TEXT PRIMARY KEY,
        setting_value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_username TEXT NOT NULL,
        role TEXT DEFAULT '',
        action TEXT NOT NULL,
        entity TEXT DEFAULT '',
        details TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(date);",
    "CREATE INDEX IF NOT EXISTS idx_attendance_user_date ON attendance(user_id, date);",
    "CREATE INDEX IF NOT EXISTS idx_users_department ON users(department);",
    "CREATE INDEX IF NOT EXISTS idx_users_branch ON users(branch);",
    "CREATE INDEX IF NOT EXISTS idx_leaves_dates ON leave_requests(start_date, end_date);",
    "CREATE INDEX IF NOT EXISTS idx_holidays_date ON holidays(holiday_date);",
]

MYSQL_DDL_STATEMENTS: list[str] = [
    """CREATE TABLE IF NOT EXISTS admins (
        admin_id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(60) NOT NULL UNIQUE,
        full_name VARCHAR(120) NOT NULL DEFAULT 'System Administrator',
        email VARCHAR(160) DEFAULT '',
        role VARCHAR(30) NOT NULL DEFAULT 'HR_ADMIN',
        password_hash VARCHAR(255) NOT NULL,
        is_active TINYINT(1) NOT NULL DEFAULT 1,
        failed_attempts INT NOT NULL DEFAULT 0,
        locked_until VARCHAR(32) DEFAULT '',
        last_login VARCHAR(32) DEFAULT '',
        created_at VARCHAR(32) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS shifts (
        shift_id INT AUTO_INCREMENT PRIMARY KEY,
        shift_name VARCHAR(80) NOT NULL UNIQUE,
        start_time VARCHAR(8) NOT NULL,
        end_time VARCHAR(8) NOT NULL,
        grace_minutes INT NOT NULL DEFAULT 15,
        full_day_hours DOUBLE NOT NULL DEFAULT 8.0,
        half_day_hours DOUBLE NOT NULL DEFAULT 4.0,
        is_active TINYINT(1) NOT NULL DEFAULT 1,
        created_at VARCHAR(32) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS users (
        user_id VARCHAR(32) PRIMARY KEY,
        full_name VARCHAR(120) NOT NULL,
        email VARCHAR(160) DEFAULT '',
        department VARCHAR(100) NOT NULL,
        course VARCHAR(100) NOT NULL,
        branch VARCHAR(100) NOT NULL DEFAULT 'Ahmedabad HQ',
        shift_id INT NULL,
        contact_number VARCHAR(30) DEFAULT '',
        date_of_joining VARCHAR(10) DEFAULT '',
        is_active TINYINT(1) NOT NULL DEFAULT 1,
        face_dataset_path VARCHAR(255) DEFAULT '',
        created_at VARCHAR(32) NOT NULL,
        updated_at VARCHAR(32) NOT NULL,
        INDEX idx_users_dept (department),
        INDEX idx_users_branch (branch),
        CONSTRAINT fk_users_shift FOREIGN KEY (shift_id) REFERENCES shifts(shift_id) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS attendance (
        attendance_id INT AUTO_INCREMENT PRIMARY KEY,
        user_id VARCHAR(32) NOT NULL,
        name VARCHAR(120) NOT NULL,
        branch VARCHAR(100) DEFAULT '',
        shift_name VARCHAR(80) DEFAULT '',
        date VARCHAR(10) NOT NULL,
        check_in_time VARCHAR(12) NOT NULL,
        check_out_time VARCHAR(12) DEFAULT '',
        worked_hours DOUBLE DEFAULT 0.0,
        overtime_hours DOUBLE DEFAULT 0.0,
        status VARCHAR(24) NOT NULL DEFAULT 'Present',
        confidence DOUBLE DEFAULT 0.0,
        source VARCHAR(40) NOT NULL DEFAULT 'Biometric-LBPH',
        notes VARCHAR(255) DEFAULT '',
        UNIQUE KEY uq_attendance_user_date (user_id, date),
        INDEX idx_att_date (date),
        CONSTRAINT fk_attendance_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS holidays (
        holiday_id INT AUTO_INCREMENT PRIMARY KEY,
        holiday_date VARCHAR(10) NOT NULL UNIQUE,
        title VARCHAR(120) NOT NULL,
        branch VARCHAR(100) NOT NULL DEFAULT 'All Branches',
        created_at VARCHAR(32) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS leave_requests (
        leave_id INT AUTO_INCREMENT PRIMARY KEY,
        user_id VARCHAR(32) NOT NULL,
        leave_type VARCHAR(60) NOT NULL,
        start_date VARCHAR(10) NOT NULL,
        end_date VARCHAR(10) NOT NULL,
        reason VARCHAR(255) DEFAULT '',
        status VARCHAR(20) NOT NULL DEFAULT 'Pending',
        approved_by VARCHAR(60) DEFAULT '',
        created_at VARCHAR(32) NOT NULL,
        updated_at VARCHAR(32) NOT NULL,
        INDEX idx_leave_dates (start_date, end_date),
        CONSTRAINT fk_leave_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS app_settings (
        setting_key VARCHAR(80) PRIMARY KEY,
        setting_value TEXT NOT NULL,
        updated_at VARCHAR(32) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
    """CREATE TABLE IF NOT EXISTS audit_logs (
        log_id INT AUTO_INCREMENT PRIMARY KEY,
        admin_username VARCHAR(60) NOT NULL,
        role VARCHAR(30) DEFAULT '',
        action VARCHAR(80) NOT NULL,
        entity VARCHAR(80) DEFAULT '',
        details TEXT,
        created_at VARCHAR(32) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;""",
]


def initialize_database(db: DatabaseManager, password_hasher=None) -> None:
    statements = SQLITE_DDL_STATEMENTS if db.backend == "sqlite" else MYSQL_DDL_STATEMENTS
    with db.connection() as conn:
        cur = conn.cursor()
        for ddl in statements:
            cur.execute(ddl)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for shift in DEFAULT_SHIFTS:
        if not db.fetch_one("SELECT shift_id FROM shifts WHERE shift_name = ?", (shift["shift_name"],)):
            db.execute(
                """
                INSERT INTO shifts (
                    shift_name, start_time, end_time, grace_minutes,
                    full_day_hours, half_day_hours, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (shift["shift_name"], shift["start_time"], shift["end_time"], shift["grace_minutes"], shift["full_day_hours"], shift["half_day_hours"], now),
            )

    for key, value in DEFAULT_APP_SETTINGS.items():
        if not db.fetch_one("SELECT setting_key FROM app_settings WHERE setting_key = ?", (key,)):
            db.execute(
                "INSERT INTO app_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
                (key, value, now),
            )

    row = db.fetch_one("SELECT COUNT(*) AS cnt FROM admins")
    if int(row["cnt"] if row else 0) == 0:
        if password_hasher is None:
            from services.auth_service import hash_password

            password_hasher = hash_password
        db.execute(
            """
            INSERT INTO admins (username, full_name, email, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (DEFAULT_ADMIN_USERNAME, "Corporate Super Admin", "admin@globaltech.local", DEFAULT_ADMIN_ROLE, password_hasher(DEFAULT_ADMIN_PASSWORD), now),
        )
        logger.info("Seeded default SUPER_ADMIN account '%s'.", DEFAULT_ADMIN_USERNAME)
