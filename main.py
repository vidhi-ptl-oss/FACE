"""Entry point for VisionAttend AI — MNC Enterprise Workforce Attendance System."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import messagebox

from config.settings import ensure_directories
from database.connection import DatabaseError, DatabaseManager
from database.schema import initialize_database
from utils.logger import get_logger


def main() -> int:
    ensure_directories()
    logger = get_logger("main")
    logger.info("Starting VisionAttend Enterprise v2.1...")

    try:
        db = DatabaseManager()
        initialize_database(db)
    except DatabaseError as exc:
        logger.exception("Database initialization failed: %s", exc)
        root = tk.Tk(); root.withdraw()
        messagebox.showerror("Database Error", f"Unable to connect to database:\n\n{exc}")
        root.destroy()
        return 1

    from ui.app import AttendanceApp

    app = AttendanceApp(db)
    app.run()
    logger.info("Application closed cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
