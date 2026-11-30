"""Database connection and schema initialization for the Trainer Management Platform."""

import os
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "trainer.db")


def get_db_path() -> str:
    """Return the active SQLite database file path."""
    return os.environ.get("TRAINER_DB_PATH", DEFAULT_DB_PATH)


def get_db_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Create and return a SQLite connection with foreign keys and Row factory enabled."""
    target_path = db_path or get_db_path()
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | None = None) -> None:
    """Initialize all required database tables, indexes, and default admin account."""
    conn = get_db_connection(db_path)
    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS Admin (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS Trainers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trainer_code TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT NOT NULL,
                qualification TEXT NOT NULL,
                specialization TEXT NOT NULL,
                years_experience INTEGER NOT NULL DEFAULT 0 CHECK (years_experience >= 0),
                skills TEXT NOT NULL,
                date_of_joining DATE NOT NULL,
                employment_status TEXT NOT NULL CHECK (employment_status IN ('Active', 'Inactive')),
                profile_description TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS Training_Programs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                program_name TEXT NOT NULL,
                description TEXT DEFAULT '',
                trainer_id INTEGER REFERENCES Trainers(id) ON DELETE SET NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                duration TEXT NOT NULL,
                location TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS Training_Sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                program_id INTEGER NOT NULL REFERENCES Training_Programs(id) ON DELETE CASCADE,
                trainer_id INTEGER NOT NULL REFERENCES Trainers(id) ON DELETE CASCADE,
                session_title TEXT NOT NULL,
                session_date DATE NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Scheduled' CHECK (status IN ('Scheduled', 'Completed', 'Cancelled')),
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS Attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trainer_id INTEGER NOT NULL REFERENCES Trainers(id) ON DELETE CASCADE,
                session_id INTEGER REFERENCES Training_Sessions(id) ON DELETE SET NULL,
                attendance_date DATE NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('Present', 'Absent', 'Leave')),
                remarks TEXT DEFAULT '',
                recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_attendance_unique_entry
            ON Attendance (trainer_id, attendance_date, COALESCE(session_id, 0));
            """
        )

        # Seed default admin account if Admin table is empty
        existing_admin = cursor.execute("SELECT COUNT(*) FROM Admin").fetchone()[0]
        if existing_admin == 0:
            default_user = os.environ.get("ADMIN_USERNAME", "admin")
            default_pass = os.environ.get("ADMIN_PASSWORD", "admin123")
            default_name = os.environ.get("ADMIN_FULL_NAME", "System Administrator")
            cursor.execute(
                """
                INSERT INTO Admin (username, full_name, password_hash)
                VALUES (?, ?, ?)
                """,
                (default_user, default_name, generate_password_hash(default_pass)),
            )

        conn.commit()
    finally:
        conn.close()
