"""Flask application for the Trainer Management Platform."""

import csv
import io
import os
import re
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

import models
from database import init_db

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_TRAINER_STATUSES = {"Active", "Inactive"}
VALID_SESSION_STATUSES = {"Scheduled", "Completed", "Cancelled"}
VALID_ATTENDANCE_STATUSES = {"Present", "Absent", "Leave"}


def create_app() -> Flask:
    """Create and configure the Flask application instance."""
    flask_app = Flask(__name__)
    flask_app.secret_key = os.environ.get(
        "FLASK_SECRET_KEY", "trainer-management-dev-secret-key-change-in-prod"
    )
    init_db()
    return flask_app


app = create_app()


# ---------------------------------------------------------------------------
# Auth & Validation Helpers
# ---------------------------------------------------------------------------

def login_required(view_func):
    """Ensure the user is authenticated as an admin before accessing a route."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "admin_id" not in session:
            flash("Please log in to access the Trainer Management Platform.", "warning")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


def _is_valid_date(date_str: str) -> bool:
    """Validate ISO YYYY-MM-DD date string."""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _is_valid_time(time_str: str) -> bool:
    """Validate 24-hour HH:MM time string."""
    try:
        datetime.strptime(time_str, "%H:%M")
        return True
    except ValueError:
        return False


def _parse_trainer_form(form) -> tuple[dict, list[str]]:
    """Extract and validate trainer fields from a submitted form."""
    errors: list[str] = []
    data = {
        "trainer_code": form.get("trainer_code", "").strip().upper(),
        "full_name": form.get("full_name", "").strip(),
        "email": form.get("email", "").strip().lower(),
        "phone": form.get("phone", "").strip(),
        "qualification": form.get("qualification", "").strip(),
        "specialization": form.get("specialization", "").strip(),
        "years_experience": form.get("years_experience", "0").strip(),
        "skills": form.get("skills", "").strip(),
        "date_of_joining": form.get("date_of_joining", "").strip(),
        "employment_status": form.get("employment_status", "Active").strip(),
        "profile_description": form.get("profile_description", "").strip(),
    }

    required_fields = [
        ("trainer_code", "Trainer ID"),
        ("full_name", "Full name"),
        ("email", "Email address"),
        ("phone", "Phone number"),
        ("qualification", "Qualification"),
        ("specialization", "Specialization"),
        ("skills", "Skills"),
        ("date_of_joining", "Date of joining"),
    ]
    for key, label in required_fields:
        if not data[key]:
            errors.append(f"{label} is required.")

    if data["email"] and not EMAIL_REGEX.match(data["email"]):
        errors.append("Please enter a valid email address.")

    try:
        exp_val = int(data["years_experience"])
        if exp_val < 0 or exp_val > 70:
            errors.append("Years of experience must be between 0 and 70.")
        data["years_experience"] = exp_val
    except ValueError:
        errors.append("Years of experience must be a valid whole number.")

    if data["date_of_joining"] and not _is_valid_date(data["date_of_joining"]):
        errors.append("Date of joining must be a valid date (YYYY-MM-DD).")

    if data["employment_status"] not in VALID_TRAINER_STATUSES:
        errors.append("Employment status must be Active or Inactive.")

    return data, errors


def _parse_program_form(form) -> tuple[dict, list[str]]:
    """Extract and validate training program fields from a submitted form."""
    errors: list[str] = []
    raw_trainer_id = form.get("trainer_id", "").strip()
    trainer_id = None
    if raw_trainer_id:
        try:
            trainer_id = int(raw_trainer_id)
        except ValueError:
            errors.append("Selected trainer is invalid.")

    data = {
        "program_name": form.get("program_name", "").strip(),
        "description": form.get("description", "").strip(),
        "trainer_id": trainer_id,
        "start_date": form.get("start_date", "").strip(),
        "end_date": form.get("end_date", "").strip(),
        "duration": form.get("duration", "").strip(),
        "location": form.get("location", "").strip(),
    }

    if not data["program_name"]:
        errors.append("Program name is required.")
    if not data["duration"]:
        errors.append("Duration is required.")
    if not data["location"]:
        errors.append("Location is required.")
    if not _is_valid_date(data["start_date"]) or not _is_valid_date(data["end_date"]):
        errors.append("Valid start and end dates are required.")
    elif data["end_date"] < data["start_date"]:
        errors.append("End date cannot be earlier than start date.")

    return data, errors


def _parse_session_form(form) -> tuple[dict, list[str]]:
    """Extract and validate training session schedule fields from a submitted form."""
    errors: list[str] = []
    data = {
        "program_id": form.get("program_id", "").strip(),
        "trainer_id": form.get("trainer_id", "").strip(),
        "session_title": form.get("session_title", "").strip(),
        "session_date": form.get("session_date", "").strip(),
        "start_time": form.get("start_time", "").strip(),
        "end_time": form.get("end_time", "").strip(),
        "status": form.get("status", "Scheduled").strip(),
        "notes": form.get("notes", "").strip(),
    }

    try:
        data["program_id"] = int(data["program_id"])
    except ValueError:
        errors.append("Please select a valid training program.")

    try:
        data["trainer_id"] = int(data["trainer_id"])
    except ValueError:
        errors.append("Please select a valid trainer.")

    if not data["session_title"]:
        errors.append("Session title is required.")

    if not _is_valid_date(data["session_date"]):
        errors.append("Please provide a valid session date.")

    if not _is_valid_time(data["start_time"]) or not _is_valid_time(data["end_time"]):
        errors.append("Please provide valid start and end times.")
    elif data["end_time"] <= data["start_time"]:
        errors.append("End time must be later than start time.")

    if data["status"] not in VALID_SESSION_STATUSES:
        errors.append("Invalid session status selected.")

    return data, errors


def _build_csv_response(headers: list[str], rows: list[list], filename: str) -> Response:
    """Stream a CSV file download response."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------------------
# Context Processor
# ---------------------------------------------------------------------------

@app.context_processor
def inject_globals():
    """Make current date and logged-in admin name available across templates."""
    return {
        "today_date": date.today().isoformat(),
        "admin_name": session.get("admin_full_name", "Administrator"),
    }


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Redirect root URL based on authentication state."""
    if "admin_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate administrator and initialize session."""
    if "admin_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter both username and password.", "danger")
            return render_template("login.html")

        admin = models.get_admin_by_username(username)
        if admin and check_password_hash(admin["password_hash"], password):
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            session["admin_full_name"] = admin["full_name"]
            flash(f"Welcome back, {admin['full_name']}!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    """Clear admin session and redirect to login."""
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Dashboard Route
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    """Render main administrative dashboard with summary metrics and activities."""
    data = models.get_dashboard_data()
    return render_template("dashboard.html", **data)


# ---------------------------------------------------------------------------
# Trainer Management Routes
# ---------------------------------------------------------------------------

@app.route("/trainers")
@login_required
def trainers():
    """List trainers with search and specialization/status filtering."""
    search = request.args.get("q", "").strip()
    specialization = request.args.get("specialization", "").strip()
    status = request.args.get("status", "").strip()

    trainer_list = models.get_trainers(
        search=search, specialization=specialization, status=status
    )
    specializations = models.get_trainer_specializations()

    return render_template(
        "trainers.html",
        trainers=trainer_list,
        specializations=specializations,
        search=search,
        selected_specialization=specialization,
        selected_status=status,
    )


@app.route("/trainers/add", methods=["GET", "POST"])
@login_required
def add_trainer():
    """Render and handle the Add Trainer form."""
    if request.method == "POST":
        data, errors = _parse_trainer_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "add_trainer.html",
                form_data=request.form,
                suggested_code=request.form.get("trainer_code", ""),
            )

        try:
            models.create_trainer(data)
            flash(f"Trainer '{data['full_name']}' added successfully.", "success")
            return redirect(url_for("trainers"))
        except sqlite3.IntegrityError:
            flash("A trainer with that Trainer ID or Email already exists.", "danger")
            return render_template(
                "add_trainer.html",
                form_data=request.form,
                suggested_code=request.form.get("trainer_code", ""),
            )

    suggested_code = models.get_next_trainer_code()
    return render_template(
        "add_trainer.html", form_data={}, suggested_code=suggested_code
    )


@app.route("/trainers/edit/<int:trainer_id>", methods=["GET", "POST"])
@login_required
def edit_trainer(trainer_id: int):
    """Render and handle the Edit Trainer form."""
    trainer = models.get_trainer_by_id(trainer_id)
    if not trainer:
        flash("Trainer record not found.", "danger")
        return redirect(url_for("trainers"))

    if request.method == "POST":
        data, errors = _parse_trainer_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("edit_trainer.html", trainer=request.form, trainer_id=trainer_id)

        try:
            models.update_trainer(trainer_id, data)
            flash(f"Trainer '{data['full_name']}' updated successfully.", "success")
            return redirect(url_for("trainers"))
        except sqlite3.IntegrityError:
            flash("Another trainer already uses that Trainer ID or Email.", "danger")
            return render_template("edit_trainer.html", trainer=request.form, trainer_id=trainer_id)

    return render_template("edit_trainer.html", trainer=trainer, trainer_id=trainer_id)


@app.route("/trainers/delete/<int:trainer_id>", methods=["POST"])
@login_required
def delete_trainer(trainer_id: int):
    """Delete a trainer record."""
    trainer = models.get_trainer_by_id(trainer_id)
    if not trainer:
        flash("Trainer record not found.", "danger")
    else:
        models.delete_trainer(trainer_id)
        flash(f"Trainer '{trainer['full_name']}' deleted successfully.", "success")
    return redirect(url_for("trainers"))


# ---------------------------------------------------------------------------
# Training Program Management Routes
# ---------------------------------------------------------------------------

@app.route("/training")
@login_required
def training():
    """List training programs and load trainer choices for modals."""
    search = request.args.get("q", "").strip()
    programs = models.get_training_programs(search=search)
    trainer_list = models.get_trainers()
    return render_template(
        "training.html",
        programs=programs,
        trainers=trainer_list,
        search=search,
    )


@app.route("/training/add", methods=["POST"])
@login_required
def add_training():
    """Create a new training program."""
    data, errors = _parse_program_form(request.form)
    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("training"))

    try:
        models.create_training_program(data)
        flash(f"Training program '{data['program_name']}' created.", "success")
    except sqlite3.IntegrityError:
        flash("Unable to save training program due to invalid trainer reference.", "danger")
    return redirect(url_for("training"))


@app.route("/training/edit/<int:program_id>", methods=["POST"])
@login_required
def edit_training(program_id: int):
    """Update an existing training program."""
    data, errors = _parse_program_form(request.form)
    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("training"))

    if models.update_training_program(program_id, data):
        flash(f"Training program '{data['program_name']}' updated.", "success")
    else:
        flash("Training program not found.", "danger")
    return redirect(url_for("training"))


@app.route("/training/delete/<int:program_id>", methods=["POST"])
@login_required
def delete_training(program_id: int):
    """Delete a training program."""
    if models.delete_training_program(program_id):
        flash("Training program deleted successfully.", "success")
    else:
        flash("Training program not found.", "danger")
    return redirect(url_for("training"))


# ---------------------------------------------------------------------------
# Schedule Management Routes
# ---------------------------------------------------------------------------

@app.route("/schedules")
@login_required
def schedules():
    """Display upcoming, completed, and filtered training schedules."""
    trainer_id = request.args.get("trainer_id", "").strip()
    status = request.args.get("status", "").strip()
    scope = request.args.get("scope", "all").strip()
    if scope not in {"all", "upcoming", "completed"}:
        scope = "all"

    session_list = models.get_sessions(trainer_id=trainer_id, status=status, scope=scope)
    upcoming_count = len(models.get_sessions(scope="upcoming"))
    completed_count = len(models.get_sessions(scope="completed"))
    trainer_list = models.get_trainers()
    program_list = models.get_training_programs()

    return render_template(
        "schedules.html",
        sessions=session_list,
        trainers=trainer_list,
        programs=program_list,
        selected_trainer_id=trainer_id,
        selected_status=status,
        selected_scope=scope,
        upcoming_count=upcoming_count,
        completed_count=completed_count,
    )


@app.route("/schedules/add", methods=["POST"])
@login_required
def add_schedule():
    """Create a scheduled training session after checking for trainer time conflicts."""
    data, errors = _parse_session_form(request.form)
    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("schedules"))

    if data["status"] != "Cancelled":
        conflict = models.find_schedule_conflict(
            trainer_id=data["trainer_id"],
            session_date=data["session_date"],
            start_time=data["start_time"],
            end_time=data["end_time"],
        )
        if conflict:
            flash(
                f"Scheduling conflict: Trainer is already assigned to '{conflict['session_title']}' "
                f"({conflict['program_name']}) from {conflict['start_time']} to {conflict['end_time']} "
                f"on {data['session_date']}.",
                "danger",
            )
            return redirect(url_for("schedules"))

    try:
        models.create_session(data)
        flash(f"Session '{data['session_title']}' scheduled successfully.", "success")
    except sqlite3.IntegrityError:
        flash("Failed to schedule session. Verify the selected program and trainer exist.", "danger")
    return redirect(url_for("schedules"))


@app.route("/schedules/edit/<int:session_id>", methods=["POST"])
@login_required
def edit_schedule(session_id: int):
    """Update a training session after verifying no schedule conflicts."""
    data, errors = _parse_session_form(request.form)
    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("schedules"))

    if data["status"] != "Cancelled":
        conflict = models.find_schedule_conflict(
            trainer_id=data["trainer_id"],
            session_date=data["session_date"],
            start_time=data["start_time"],
            end_time=data["end_time"],
            exclude_session_id=session_id,
        )
        if conflict:
            flash(
                f"Scheduling conflict: Trainer is already booked for '{conflict['session_title']}' "
                f"from {conflict['start_time']} to {conflict['end_time']} on {data['session_date']}.",
                "danger",
            )
            return redirect(url_for("schedules"))

    if models.update_session(session_id, data):
        flash(f"Session '{data['session_title']}' updated successfully.", "success")
    else:
        flash("Session not found.", "danger")
    return redirect(url_for("schedules"))


@app.route("/schedules/delete/<int:session_id>", methods=["POST"])
@login_required
def delete_schedule(session_id: int):
    """Delete a scheduled training session."""
    if models.delete_session(session_id):
        flash("Training session deleted successfully.", "success")
    else:
        flash("Training session not found.", "danger")
    return redirect(url_for("schedules"))


# ---------------------------------------------------------------------------
# Attendance Management Routes
# ---------------------------------------------------------------------------

@app.route("/attendance")
@login_required
def attendance():
    """Display attendance marking form, percentage summary, and filtered history."""
    trainer_id = request.args.get("trainer_id", "").strip()
    attendance_date = request.args.get("date", "").strip()

    records = models.get_attendance_records(
        trainer_id=trainer_id, attendance_date=attendance_date
    )
    summary = models.get_attendance_summary(trainer_id=trainer_id)
    trainer_list = models.get_trainers()
    session_list = models.get_sessions()

    return render_template(
        "attendance.html",
        records=records,
        summary=summary,
        trainers=trainer_list,
        sessions=session_list,
        selected_trainer_id=trainer_id,
        selected_date=attendance_date,
    )


@app.route("/attendance/mark", methods=["POST"])
@login_required
def mark_attendance():
    """Record a trainer attendance entry."""
    raw_trainer = request.form.get("trainer_id", "").strip()
    raw_session = request.form.get("session_id", "").strip()
    att_date = request.form.get("attendance_date", "").strip()
    status = request.form.get("status", "").strip()
    remarks = request.form.get("remarks", "").strip()

    errors = []
    try:
        trainer_id = int(raw_trainer)
    except ValueError:
        trainer_id = None
        errors.append("Please select a valid trainer.")

    session_id = None
    if raw_session:
        try:
            session_id = int(raw_session)
        except ValueError:
            errors.append("Selected session is invalid.")

    if not _is_valid_date(att_date):
        errors.append("Please provide a valid attendance date.")

    if status not in VALID_ATTENDANCE_STATUSES:
        errors.append("Attendance status must be Present, Absent, or Leave.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("attendance"))

    try:
        models.mark_attendance(
            {
                "trainer_id": trainer_id,
                "session_id": session_id,
                "attendance_date": att_date,
                "status": status,
                "remarks": remarks,
            }
        )
        flash("Attendance recorded successfully.", "success")
    except sqlite3.IntegrityError:
        flash(
            "Attendance for this trainer on that date/session has already been recorded.",
            "danger",
        )
    return redirect(url_for("attendance"))


@app.route("/attendance/delete/<int:attendance_id>", methods=["POST"])
@login_required
def delete_attendance(attendance_id: int):
    """Delete an attendance entry."""
    if models.delete_attendance(attendance_id):
        flash("Attendance record removed.", "success")
    else:
        flash("Attendance record not found.", "danger")
    return redirect(url_for("attendance"))


# ---------------------------------------------------------------------------
# Reports & CSV Export Routes
# ---------------------------------------------------------------------------

@app.route("/reports")
@login_required
def reports():
    """Render filtered administrative reports across four categories."""
    report_type = request.args.get("type", "trainers").strip()
    if report_type not in {"trainers", "sessions", "attendance", "performance"}:
        report_type = "trainers"

    trainer_id = request.args.get("trainer_id", "").strip()
    specialization = request.args.get("specialization", "").strip()
    status = request.args.get("status", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    rows = []
    if report_type == "trainers":
        rows = models.get_trainer_report(specialization=specialization, status=status)
    elif report_type == "sessions":
        rows = models.get_sessions_report(
            trainer_id=trainer_id, start_date=start_date, end_date=end_date, status=status
        )
    elif report_type == "attendance":
        rows = models.get_attendance_report(
            trainer_id=trainer_id, start_date=start_date, end_date=end_date
        )
    elif report_type == "performance":
        rows = models.get_performance_report(specialization=specialization, status=status)

    return render_template(
        "reports.html",
        report_type=report_type,
        rows=rows,
        trainers=models.get_trainers(),
        specializations=models.get_trainer_specializations(),
        selected_trainer_id=trainer_id,
        selected_specialization=specialization,
        selected_status=status,
        start_date=start_date,
        end_date=end_date,
    )


@app.route("/reports/export/<report_type>")
@login_required
def export_report(report_type: str):
    """Export the requested filtered report as a downloadable CSV file."""
    trainer_id = request.args.get("trainer_id", "").strip()
    specialization = request.args.get("specialization", "").strip()
    status = request.args.get("status", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    if report_type == "trainers":
        records = models.get_trainer_report(specialization=specialization, status=status)
        headers = [
            "Trainer ID", "Full Name", "Email", "Phone", "Qualification",
            "Specialization", "Years Experience", "Skills", "Date of Joining", "Status",
        ]
        rows = [
            [
                r["trainer_code"], r["full_name"], r["email"], r["phone"],
                r["qualification"], r["specialization"], r["years_experience"],
                r["skills"], r["date_of_joining"], r["employment_status"],
            ]
            for r in records
        ]
        return _build_csv_response(headers, rows, "trainer_details_report.csv")

    if report_type == "sessions":
        records = models.get_sessions_report(
            trainer_id=trainer_id, start_date=start_date, end_date=end_date, status=status
        )
        headers = [
            "Session Title", "Program Name", "Location", "Trainer ID", "Trainer Name",
            "Session Date", "Start Time", "End Time", "Status", "Notes",
        ]
        rows = [
            [
                r["session_title"], r["program_name"], r["location"], r["trainer_code"],
                r["trainer_name"], r["session_date"], r["start_time"], r["end_time"],
                r["status"], r["notes"],
            ]
            for r in records
        ]
        return _build_csv_response(headers, rows, "training_sessions_report.csv")

    if report_type == "attendance":
        records = models.get_attendance_report(
            trainer_id=trainer_id, start_date=start_date, end_date=end_date
        )
        headers = [
            "Date", "Trainer ID", "Trainer Name", "Specialization",
            "Session", "Program", "Status", "Remarks",
        ]
        rows = [
            [
                r["attendance_date"], r["trainer_code"], r["trainer_name"],
                r["specialization"], r["session_title"] or "General",
                r["program_name"] or "-", r["status"], r["remarks"],
            ]
            for r in records
        ]
        return _build_csv_response(headers, rows, "trainer_attendance_report.csv")

    if report_type == "performance":
        records = models.get_performance_report(specialization=specialization, status=status)
        headers = [
            "Trainer ID", "Trainer Name", "Specialization", "Experience (Yrs)",
            "Status", "Assigned Programs", "Total Sessions", "Completed Sessions",
            "Completion %", "Attendance Records", "Present Count", "Attendance %",
        ]
        rows = [
            [
                r["trainer_code"], r["full_name"], r["specialization"],
                r["years_experience"], r["employment_status"], r["assigned_programs"],
                r["total_sessions"], r["completed_sessions"], f"{r['completion_pct']}%",
                r["attendance_total"], r["present_count"], f"{r['attendance_pct']}%",
            ]
            for r in records
        ]
        return _build_csv_response(headers, rows, "trainer_performance_report.csv")

    flash("Invalid report type requested for export.", "danger")
    return redirect(url_for("reports"))


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def page_not_found(_error):
    """Handle 404 errors gracefully."""
    flash("The requested page could not be found.", "warning")
    return redirect(url_for("dashboard" if "admin_id" in session else "login"))


@app.errorhandler(500)
def internal_error(_error):
    """Handle unexpected server errors gracefully."""
    flash("An unexpected server error occurred. Please try again.", "danger")
    return redirect(url_for("dashboard" if "admin_id" in session else "login"))


if __name__ == "__main__":
    app.run(debug=True)
