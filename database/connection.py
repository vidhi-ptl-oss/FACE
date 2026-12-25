"""Thread-safe database connection manager supporting SQLite and MySQL."""

from __future__ import annotations

import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from config.settings import DB_BACKEND, MYSQL_CONFIG, SQLITE_DB_PATH, ensure_directories
from utils.logger import get_logger

logger = get_logger("database.connection")


class DatabaseError(RuntimeError):
    """Domain-specific exception for database connectivity or query failures."""


class DatabaseManager:
    def __init__(
        self,
        backend: str | None = None,
        sqlite_path: Path | str | None = None,
        mysql_config: dict[str, Any] | None = None,
    ) -> None:
        ensure_directories()
        self.backend = (backend or DB_BACKEND).lower()
        self.sqlite_path = Path(sqlite_path) if sqlite_path else SQLITE_DB_PATH
        self.mysql_config = dict(mysql_config or MYSQL_CONFIG)
        self._lock = threading.RLock()

        if self.backend not in {"sqlite", "mysql"}:
            logger.warning("Unknown DB_BACKEND '%s'. Falling back to sqlite.", self.backend)
            self.backend = "sqlite"
        if self.backend == "sqlite":
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def placeholder(self) -> str:
        return "?" if self.backend == "sqlite" else "%s"

    def _connect_sqlite(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.sqlite_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _connect_mysql(self) -> Any:
        try:
            import pymysql
            import pymysql.cursors

            return pymysql.connect(
                host=str(self.mysql_config.get("host", "localhost")),
                port=int(self.mysql_config.get("port", 3306)),
                user=str(self.mysql_config.get("user", "root")),
                password=str(self.mysql_config.get("password", "")),
                database=str(self.mysql_config.get("database", "visionattend_mnc")),
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
                connect_timeout=8,
            )
        except ImportError:
            try:
                import mysql.connector

                return mysql.connector.connect(
                    host=str(self.mysql_config.get("host", "localhost")),
                    port=int(self.mysql_config.get("port", 3306)),
                    user=str(self.mysql_config.get("user", "root")),
                    password=str(self.mysql_config.get("password", "")),
                    database=str(self.mysql_config.get("database", "visionattend_mnc")),
                    connection_timeout=8,
                )
            except ImportError as exc:
                raise DatabaseError(
                    "MySQL backend requested, but neither 'pymysql' nor 'mysql-connector-python' is installed."
                ) from exc

    @contextmanager
    def connection(self) -> Iterator[Any]:
        with self._lock:
            conn = None
            try:
                conn = self._connect_sqlite() if self.backend == "sqlite" else self._connect_mysql()
                yield conn
                conn.commit()
            except DatabaseError:
                if conn is not None:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                raise
            except Exception as exc:
                if conn is not None:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                logger.exception("Database operation failed: %s", exc)
                raise DatabaseError(f"Database error: {exc}") from exc
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def _adapt_query(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.backend == "mysql" else sql

    def _cursor(self, conn: Any) -> Any:
        if self.backend == "mysql" and hasattr(conn, "cursor"):
            try:
                return conn.cursor(dictionary=True)
            except TypeError:
                return conn.cursor()
        return conn.cursor()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self.connection() as conn:
            cur = self._cursor(conn)
            cur.execute(self._adapt_query(sql), params)
            return int(cur.rowcount)

    def execute_insert(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self.connection() as conn:
            cur = self._cursor(conn)
            cur.execute(self._adapt_query(sql), params)
            return int(getattr(cur, "lastrowid", 0) or 0)

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connection() as conn:
            cur = self._cursor(conn)
            cur.execute(self._adapt_query(sql), params)
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connection() as conn:
            cur = self._cursor(conn)
            cur.execute(self._adapt_query(sql), params)
            return [dict(r) for r in cur.fetchall()]

    def backup_sqlite(self, destination_dir: Path | str | None = None) -> Path:
        if self.backend != "sqlite":
            raise DatabaseError("Direct file backup is available for SQLite backend only.")
        target_dir = Path(destination_dir) if destination_dir else self.sqlite_path.parent / "backups"
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = target_dir / f"attendance_backup_{stamp}.db"
        with self._lock:
            shutil.copy2(self.sqlite_path, backup_path)
        logger.info("SQLite backup created at %s", backup_path)
        return backup_path

    def test_connection(self) -> tuple[bool, str]:
        try:
            row = self.fetch_one("SELECT 1 AS ok")
            if row and row.get("ok") == 1:
                return True, f"Connected to {self.backend.upper()} successfully."
            return False, "Unexpected response from database health check."
        except DatabaseError as exc:
            return False, str(exc)
