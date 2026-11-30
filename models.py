"""Data access and business query helpers for the Trainer Management Platform."""

from datetime import date
from database import get_db_connection


# ---------------------------------------------------------------------------
# Admin Authentication
# ---------------------------------------------------------------------------

def get_admin_by_username(username: str):
    """Fetch an admin record by username."""
    conn = get_db_connection()
    try:
        return conn.execute(
            "SELECT * FROM Admin WHERE username = ?", (username.strip(),)
        ).fetchone()
    finally:
        conn.close()


def get_admin_by_id(admin_id: int):
    """Fetch an admin record by primary key ID."""
    conn = get_db_connection()
    try:
        return conn.execute(
            "SELECT id, username, full_name, created_at FROM Admin WHERE id = ?",
            (admin_id,),
        ).fetchone()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Dashboard Metrics & Analytics
# ---------------------------------------------------------------------------

def get_dashboard_data() -> dict:
    """Aggregate KPI counts, upcoming sessions, recent activities, and trainer stats."""
    today_iso = date.today().isoformat()
    conn = get_db_connection()
    try:
        trainer_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_trainers,
                COALESCE(SUM(CASE WHEN employment_status = 'Active' THEN 1 ELSE 0 END), 0) AS active_trainers,
                COALESCE(SUM(CASE WHEN employment_status = 'Inactive' THEN 1 ELSE 0 END), 0) AS inactive_trainers
            FROM Trainers
            """
        ).fetchone()

        session_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_sessions,
                COALESCE(SUM(CASE WHEN session_date >= ? AND status = 'Scheduled' THEN 1 ELSE 0 END), 0) AS upcoming_sessions
            FROM Training_Sessions
            """,
            (today_iso,),
        ).fetchone()

        program_count = conn.execute("SELECT COUNT(*) FROM Training_Programs").fetchone()[0]

        upcoming_list = conn.execute(
            """
            SELECT
                s.id, s.session_title, s.session_date, s.start_time, s.end_time, s.status,
                p.program_name, t.full_name AS trainer_name, t.trainer_code
            FROM Training_Sessions s
            JOIN Training_Programs p ON s.program_id = p.id
            JOIN Trainers t ON s.trainer_id = t.id
            WHERE s.session_date >= ? AND s.status = 'Scheduled'
            ORDER BY s.session_date ASC, s.start_time ASC
            LIMIT 6
            """,
            (today_iso,),
        ).fetchall()

        recent_activities = conn.execute(
            """
            SELECT activity_type, title, detail, timestamp FROM (
                SELECT
                    'Trainer' AS activity_type,
                    full_name || ' (' || trainer_code || ')' AS title,
                    'Added trainer • ' || specialization AS detail,
                    created_at AS timestamp
                FROM Trainers
                UNION ALL
                SELECT
                    'Program' AS activity_type,
                    program_name AS title,
                    'Created program • ' || location AS detail,
                    created_at AS timestamp
                FROM Training_Programs
                UNION ALL
                SELECT
                    'Session' AS activity_type,
                    session_title AS title,
                    'Scheduled for ' || session_date || ' (' || start_time || ')' AS detail,
                    created_at AS timestamp
                FROM Training_Sessions
                UNION ALL
                SELECT
                    'Attendance' AS activity_type,
                    t.full_name AS title,
                    'Marked ' || a.status || ' on ' || a.attendance_date AS detail,
                    a.recorded_at AS timestamp
                FROM Attendance a
                JOIN Trainers t ON a.trainer_id = t.id
            )
            ORDER BY timestamp DESC
            LIMIT 8
            """
        ).fetchall()

        specialization_stats = conn.execute(
            """
            SELECT
                specialization,
                COUNT(*) AS total_count,
                SUM(CASE WHEN employment_status = 'Active' THEN 1 ELSE 0 END) AS active_count
            FROM Trainers
            GROUP BY specialization
            ORDER BY total_count DESC, specialization ASC
            LIMIT 6
            """
        ).fetchall()

        trainer_stats = conn.execute(
            """
            SELECT
                t.id,
                t.trainer_code,
                t.full_name,
                t.specialization,
                t.employment_status,
                COUNT(DISTINCT s.id) AS total_sessions,
                COUNT(DISTINCT a.id) AS attendance_total,
                COALESCE(SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END), 0) AS present_count
            FROM Trainers t
            LEFT JOIN Training_Sessions s ON s.trainer_id = t.id
            LEFT JOIN Attendance a ON a.trainer_id = t.id
            GROUP BY t.id
            ORDER BY total_sessions DESC, t.full_name ASC
            LIMIT 6
            """
        ).fetchall()

        return {
            "total_trainers": trainer_counts["total_trainers"],
            "active_trainers": trainer_counts["active_trainers"],
            "inactive_trainers": trainer_counts["inactive_trainers"],
            "total_sessions": session_counts["total_sessions"],
            "upcoming_sessions": session_counts["upcoming_sessions"],
            "total_programs": program_count,
            "upcoming_list": upcoming_list,
            "recent_activities": recent_activities,
            "specialization_stats": specialization_stats,
            "trainer_stats": trainer_stats,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Trainer Management CRUD
# ---------------------------------------------------------------------------

def get_trainers(search: str = "", specialization: str = "", status: str = ""):
    """Retrieve trainers filtered by search query, specialization, and employment status."""
    query = "SELECT * FROM Trainers WHERE 1=1"
    params: list = []

    if search.strip():
        like_term = f"%{search.strip()}%"
        query += " AND (full_name LIKE ? OR trainer_code LIKE ? OR email LIKE ?)"
        params.extend([like_term, like_term, like_term])

    if specialization.strip():
        query += " AND specialization = ?"
        params.append(specialization.strip())

    if status.strip():
        query += " AND employment_status = ?"
        params.append(status.strip())

    query += " ORDER BY created_at DESC, id DESC"

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def get_trainer_specializations() -> list[str]:
    """Return sorted distinct trainer specializations."""
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT DISTINCT specialization FROM Trainers ORDER BY specialization ASC"
        ).fetchall()
        return [row["specialization"] for row in rows]
    finally:
        conn.close()


def get_trainer_by_id(trainer_id: int):
    """Fetch a single trainer by primary key ID."""
    conn = get_db_connection()
    try:
        return conn.execute("SELECT * FROM Trainers WHERE id = ?", (trainer_id,)).fetchone()
    finally:
        conn.close()


def get_next_trainer_code() -> str:
    """Suggest the next sequential trainer code such as TRN-001."""
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_num FROM Trainers").fetchone()
        return f"TRN-{row['next_num']:03d}"
    finally:
        conn.close()


def create_trainer(data: dict) -> int:
    """Insert a new trainer and return the new ID."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO Trainers (
                trainer_code, full_name, email, phone, qualification,
                specialization, years_experience, skills, date_of_joining,
                employment_status, profile_description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["trainer_code"],
                data["full_name"],
                data["email"],
                data["phone"],
                data["qualification"],
                data["specialization"],
                data["years_experience"],
                data["skills"],
                data["date_of_joining"],
                data["employment_status"],
                data["profile_description"],
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def update_trainer(trainer_id: int, data: dict) -> bool:
    """Update an existing trainer record."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            UPDATE Trainers
            SET trainer_code = ?, full_name = ?, email = ?, phone = ?,
                qualification = ?, specialization = ?, years_experience = ?,
                skills = ?, date_of_joining = ?, employment_status = ?,
                profile_description = ?
            WHERE id = ?
            """,
            (
                data["trainer_code"],
                data["full_name"],
                data["email"],
                data["phone"],
                data["qualification"],
                data["specialization"],
                data["years_experience"],
                data["skills"],
                data["date_of_joining"],
                data["employment_status"],
                data["profile_description"],
                trainer_id,
            ),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def delete_trainer(trainer_id: int) -> bool:
    """Delete a trainer record by ID."""
    conn = get_db_connection()
    try:
        cursor = conn.execute("DELETE FROM Trainers WHERE id = ?", (trainer_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Training Program Management CRUD
# ---------------------------------------------------------------------------

def get_training_programs(search: str = ""):
    """Fetch all training programs joined with assigned trainer info and session counts."""
    query = """
        SELECT
            p.*,
            t.full_name AS trainer_name,
            t.trainer_code AS trainer_code,
            COUNT(s.id) AS session_count
        FROM Training_Programs p
        LEFT JOIN Trainers t ON p.trainer_id = t.id
        LEFT JOIN Training_Sessions s ON s.program_id = p.id
        WHERE 1=1
    """
    params: list = []
    if search.strip():
        like_term = f"%{search.strip()}%"
        query += " AND (p.program_name LIKE ? OR p.location LIKE ? OR COALESCE(t.full_name, '') LIKE ?)"
        params.extend([like_term, like_term, like_term])

    query += " GROUP BY p.id ORDER BY p.start_date DESC, p.id DESC"

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def get_training_program_by_id(program_id: int):
    """Fetch a single training program by ID."""
    conn = get_db_connection()
    try:
        return conn.execute(
            """
            SELECT p.*, t.full_name AS trainer_name, t.trainer_code AS trainer_code
            FROM Training_Programs p
            LEFT JOIN Trainers t ON p.trainer_id = t.id
            WHERE p.id = ?
            """,
            (program_id,),
        ).fetchone()
    finally:
        conn.close()


def create_training_program(data: dict) -> int:
    """Create a new training program."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO Training_Programs (
                program_name, description, trainer_id, start_date, end_date, duration, location
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["program_name"],
                data["description"],
                data["trainer_id"],
                data["start_date"],
                data["end_date"],
                data["duration"],
                data["location"],
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def update_training_program(program_id: int, data: dict) -> bool:
    """Update an existing training program."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            UPDATE Training_Programs
            SET program_name = ?, description = ?, trainer_id = ?,
                start_date = ?, end_date = ?, duration = ?, location = ?
            WHERE id = ?
            """,
            (
                data["program_name"],
                data["description"],
                data["trainer_id"],
                data["start_date"],
                data["end_date"],
                data["duration"],
                data["location"],
                program_id,
            ),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def delete_training_program(program_id: int) -> bool:
    """Delete a training program by ID."""
    conn = get_db_connection()
    try:
        cursor = conn.execute("DELETE FROM Training_Programs WHERE id = ?", (program_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Schedule Management CRUD & Conflict Detection
# ---------------------------------------------------------------------------

def get_sessions(trainer_id: str = "", status: str = "", scope: str = "all"):
    """Fetch training sessions joined with program and trainer details."""
    today_iso = date.today().isoformat()
    query = """
        SELECT
            s.*,
            p.program_name,
            p.location,
            t.full_name AS trainer_name,
            t.trainer_code AS trainer_code
        FROM Training_Sessions s
        JOIN Training_Programs p ON s.program_id = p.id
        JOIN Trainers t ON s.trainer_id = t.id
        WHERE 1=1
    """
    params: list = []

    if trainer_id:
        query += " AND s.trainer_id = ?"
        params.append(int(trainer_id))

    if status:
        query += " AND s.status = ?"
        params.append(status)

    if scope == "upcoming":
        query += " AND s.session_date >= ? AND s.status = 'Scheduled'"
        params.append(today_iso)
    elif scope == "completed":
        query += " AND (s.status = 'Completed' OR s.session_date < ?)"
        params.append(today_iso)

    order_dir = "ASC" if scope == "upcoming" else "DESC"
    query += f" ORDER BY s.session_date {order_dir}, s.start_time {order_dir}"

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def find_schedule_conflict(
    trainer_id: int,
    session_date: str,
    start_time: str,
    end_time: str,
    exclude_session_id: int | None = None,
):
    """Return an overlapping non-cancelled session for the trainer on the same date, if any."""
    query = """
        SELECT s.id, s.session_title, s.start_time, s.end_time, p.program_name
        FROM Training_Sessions s
        JOIN Training_Programs p ON s.program_id = p.id
        WHERE s.trainer_id = ?
          AND s.session_date = ?
          AND s.status != 'Cancelled'
          AND s.start_time < ?
          AND s.end_time > ?
    """
    params: list = [trainer_id, session_date, end_time, start_time]

    if exclude_session_id is not None:
        query += " AND s.id != ?"
        params.append(exclude_session_id)

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchone()
    finally:
        conn.close()


def create_session(data: dict) -> int:
    """Create a new scheduled training session."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO Training_Sessions (
                program_id, trainer_id, session_title, session_date,
                start_time, end_time, status, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["program_id"],
                data["trainer_id"],
                data["session_title"],
                data["session_date"],
                data["start_time"],
                data["end_time"],
                data["status"],
                data["notes"],
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def update_session(session_id: int, data: dict) -> bool:
    """Update an existing scheduled training session."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            UPDATE Training_Sessions
            SET program_id = ?, trainer_id = ?, session_title = ?,
                session_date = ?, start_time = ?, end_time = ?,
                status = ?, notes = ?
            WHERE id = ?
            """,
            (
                data["program_id"],
                data["trainer_id"],
                data["session_title"],
                data["session_date"],
                data["start_time"],
                data["end_time"],
                data["status"],
                data["notes"],
                session_id,
            ),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def delete_session(session_id: int) -> bool:
    """Delete a training session by ID."""
    conn = get_db_connection()
    try:
        cursor = conn.execute("DELETE FROM Training_Sessions WHERE id = ?", (session_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Attendance Management & Percentage Calculation
# ---------------------------------------------------------------------------

def get_attendance_records(trainer_id: str = "", attendance_date: str = ""):
    """Fetch attendance history filtered optionally by trainer and/or date."""
    query = """
        SELECT
            a.*,
            t.full_name AS trainer_name,
            t.trainer_code AS trainer_code,
            s.session_title,
            p.program_name
        FROM Attendance a
        JOIN Trainers t ON a.trainer_id = t.id
        LEFT JOIN Training_Sessions s ON a.session_id = s.id
        LEFT JOIN Training_Programs p ON s.program_id = p.id
        WHERE 1=1
    """
    params: list = []

    if trainer_id:
        query += " AND a.trainer_id = ?"
        params.append(int(trainer_id))

    if attendance_date:
        query += " AND a.attendance_date = ?"
        params.append(attendance_date)

    query += " ORDER BY a.attendance_date DESC, a.id DESC"

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def get_attendance_summary(trainer_id: str = ""):
    """Calculate Present, Absent, Leave counts and attendance % per trainer."""
    query = """
        SELECT
            t.id AS trainer_id,
            t.trainer_code,
            t.full_name,
            t.specialization,
            COUNT(a.id) AS total_records,
            COALESCE(SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END), 0) AS present_count,
            COALESCE(SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END), 0) AS absent_count,
            COALESCE(SUM(CASE WHEN a.status = 'Leave' THEN 1 ELSE 0 END), 0) AS leave_count
        FROM Trainers t
        LEFT JOIN Attendance a ON a.trainer_id = t.id
        WHERE 1=1
    """
    params: list = []
    if trainer_id:
        query += " AND t.id = ?"
        params.append(int(trainer_id))

    query += " GROUP BY t.id ORDER BY t.full_name ASC"

    conn = get_db_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        summary = []
        for row in rows:
            total = row["total_records"]
            pct = round((row["present_count"] / total) * 100, 1) if total > 0 else 0.0
            summary.append(
                {
                    "trainer_id": row["trainer_id"],
                    "trainer_code": row["trainer_code"],
                    "full_name": row["full_name"],
                    "specialization": row["specialization"],
                    "total_records": total,
                    "present_count": row["present_count"],
                    "absent_count": row["absent_count"],
                    "leave_count": row["leave_count"],
                    "attendance_pct": pct,
                }
            )
        return summary
    finally:
        conn.close()


def mark_attendance(data: dict) -> int:
    """Insert a trainer attendance entry."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO Attendance (trainer_id, session_id, attendance_date, status, remarks)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                data["trainer_id"],
                data["session_id"],
                data["attendance_date"],
                data["status"],
                data["remarks"],
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def delete_attendance(attendance_id: int) -> bool:
    """Delete an attendance record by ID."""
    conn = get_db_connection()
    try:
        cursor = conn.execute("DELETE FROM Attendance WHERE id = ?", (attendance_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Reports Queries
# ---------------------------------------------------------------------------

def get_trainer_report(specialization: str = "", status: str = ""):
    """Fetch trainer details report."""
    return get_trainers(specialization=specialization, status=status)


def get_sessions_report(
    trainer_id: str = "", start_date: str = "", end_date: str = "", status: str = ""
):
    """Fetch filtered training sessions report."""
    query = """
        SELECT
            s.id, s.session_title, s.session_date, s.start_time, s.end_time, s.status, s.notes,
            p.program_name, p.location,
            t.trainer_code, t.full_name AS trainer_name
        FROM Training_Sessions s
        JOIN Training_Programs p ON s.program_id = p.id
        JOIN Trainers t ON s.trainer_id = t.id
        WHERE 1=1
    """
    params: list = []

    if trainer_id:
        query += " AND s.trainer_id = ?"
        params.append(int(trainer_id))
    if start_date:
        query += " AND s.session_date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND s.session_date <= ?"
        params.append(end_date)
    if status:
        query += " AND s.status = ?"
        params.append(status)

    query += " ORDER BY s.session_date DESC, s.start_time DESC"

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def get_attendance_report(trainer_id: str = "", start_date: str = "", end_date: str = ""):
    """Fetch filtered trainer attendance report."""
    query = """
        SELECT
            a.id, a.attendance_date, a.status, a.remarks, a.recorded_at,
            t.trainer_code, t.full_name AS trainer_name, t.specialization,
            s.session_title, p.program_name
        FROM Attendance a
        JOIN Trainers t ON a.trainer_id = t.id
        LEFT JOIN Training_Sessions s ON a.session_id = s.id
        LEFT JOIN Training_Programs p ON s.program_id = p.id
        WHERE 1=1
    """
    params: list = []

    if trainer_id:
        query += " AND a.trainer_id = ?"
        params.append(int(trainer_id))
    if start_date:
        query += " AND a.attendance_date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND a.attendance_date <= ?"
        params.append(end_date)

    query += " ORDER BY a.attendance_date DESC, t.full_name ASC"

    conn = get_db_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def get_performance_report(specialization: str = "", status: str = ""):
    """Aggregate trainer performance metrics: programs, sessions, completed sessions, and attendance %."""
    query = """
        SELECT
            t.id,
            t.trainer_code,
            t.full_name,
            t.specialization,
            t.years_experience,
            t.employment_status,
            (SELECT COUNT(*) FROM Training_Programs p WHERE p.trainer_id = t.id) AS assigned_programs,
            (SELECT COUNT(*) FROM Training_Sessions s WHERE s.trainer_id = t.id) AS total_sessions,
            (SELECT COUNT(*) FROM Training_Sessions s WHERE s.trainer_id = t.id AND s.status = 'Completed') AS completed_sessions,
            (SELECT COUNT(*) FROM Attendance a WHERE a.trainer_id = t.id) AS attendance_total,
            (SELECT COUNT(*) FROM Attendance a WHERE a.trainer_id = t.id AND a.status = 'Present') AS present_count
        FROM Trainers t
        WHERE 1=1
    """
    params: list = []
    if specialization:
        query += " AND t.specialization = ?"
        params.append(specialization)
    if status:
        query += " AND t.employment_status = ?"
        params.append(status)

    query += " ORDER BY completed_sessions DESC, total_sessions DESC, t.full_name ASC"

    conn = get_db_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        results = []
        for row in rows:
            att_total = row["attendance_total"]
            att_pct = round((row["present_count"] / att_total) * 100, 1) if att_total > 0 else 0.0
            total_sess = row["total_sessions"]
            completion_pct = round((row["completed_sessions"] / total_sess) * 100, 1) if total_sess > 0 else 0.0
            results.append(
                {
                    "id": row["id"],
                    "trainer_code": row["trainer_code"],
                    "full_name": row["full_name"],
                    "specialization": row["specialization"],
                    "years_experience": row["years_experience"],
                    "employment_status": row["employment_status"],
                    "assigned_programs": row["assigned_programs"],
                    "total_sessions": total_sess,
                    "completed_sessions": row["completed_sessions"],
                    "completion_pct": completion_pct,
                    "attendance_total": att_total,
                    "present_count": row["present_count"],
                    "attendance_pct": att_pct,
                }
            )
        return results
    finally:
        conn.close()
