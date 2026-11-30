# Trainer Management Platform — Development Plan (`planning.md`)

This document outlines the complete technical architecture, database design, UI/UX specification, module-by-module implementation roadmap, and verification plan for building the **Trainer Management Platform** in accordance with [`instruction.txt`](instruction.txt).

---

## 1. Project Overview & Goals

The **Trainer Management Platform** is a centralized, responsive administrative web application designed to help organizations manage trainers, their profiles, training programs, session schedules, attendance records, and performance reporting.

### Core Objectives
- Provide secure administrator authentication and session-protected routes.
- Deliver an intuitive executive dashboard summarizing trainer counts, training sessions, recent activities, and trainer statistics.
- Support full CRUD operations with persistent SQLite storage across Trainers, Training Programs, Training Schedules, and Attendance.
- Prevent trainer scheduling conflicts when creating or updating training sessions.
- Support filtering, search, and CSV export across reporting views.
- Maintain a clean, responsive UI with zero dummy buttons or non-functional elements.

---

## 2. Technology Stack & Strict Constraints

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.x + Flask |
| **Database** | SQLite (`trainer.db`) via Python `sqlite3` |
| **Templating** | Jinja2 |
| **Frontend Structure & Styling** | HTML5, CSS3, Bootstrap 5 (CDN) |
| **Icons** | Bootstrap Icons (CDN) |
| **Client-Side Scripting** | Basic Vanilla JavaScript (only where necessary) |

### Explicit Restrictions
- **Do NOT use:** React, Angular, Vue, or any other frontend framework.
- **Do NOT use:** Node.js or npm toolchains.
- **Do NOT use:** Tailwind CSS.
- **Do NOT use:** External JavaScript libraries or frameworks (e.g., jQuery, Chart.js, DataTables). Dashboard statistics and visual indicators must rely solely on Bootstrap 5 cards, tables, badges, and progress bars / pure CSS.

---

## 3. Project Folder Structure

All application files will be organized under `trainer_management/` matching the required layout:

```text
trainer_management/
│
├── app.py                  # Flask application entry point, routes, auth, validation, CSV exports, error handlers
├── database.py             # SQLite connection helper, schema creation, foreign key pragma, seed admin setup
├── models.py               # Modular data-access functions for Admin, Trainers, Programs, Sessions, Attendance, Reports
├── requirements.txt        # Python dependencies (Flask, Werkzeug)
├── trainer.db              # SQLite database file (auto-created/initialized on first run)
│
├── templates/
│   ├── base.html           # Master layout (sidebar, top navbar, flash alerts, responsive Bootstrap 5 shell)
│   ├── login.html          # Admin login page
│   ├── dashboard.html      # KPI summary cards, upcoming sessions, recent activities, trainer stats
│   ├── trainers.html       # Trainer directory with search, specialization/status filters, delete modal
│   ├── add_trainer.html    # Create new trainer form with validation
│   ├── edit_trainer.html   # Update existing trainer form
│   ├── training.html       # Training programs list, create/edit modals, trainer assignment, detail view
│   ├── schedules.html      # Training session schedule list, create/edit forms, conflict alerts, status tabs
│   ├── attendance.html     # Mark attendance form, history table, trainer/date filters, attendance % summary
│   └── reports.html        # Tabbed/filtered reports (Trainers, Sessions, Attendance, Performance) + CSV export
│
└── static/
    ├── css/
    │   └── style.css       # Custom theme (Navy Blue, White, Light Grey), sidebar layout, responsive overrides
    ├── js/
    │   └── script.js       # Minimal vanilla JS (sidebar toggle, modal data population, client-side confirmation)
    └── images/             # Static assets (logo/favicon if needed)
```

---

## 4. Database Design (`trainer.db`)

SQLite foreign key enforcement (`PRAGMA foreign_keys = ON;`) will be enabled on every database connection in `database.py`.

### 4.1 Entity-Relationship Summary
- **Admin** manages the platform (independent authentication table).
- **Trainers** (`1`) ──< **Training_Programs** (`N`, optional assigned lead trainer via `trainer_id`).
- **Training_Programs** (`1`) ──< **Training_Sessions** (`N`, via `program_id`).
- **Trainers** (`1`) ──< **Training_Sessions** (`N`, via `trainer_id`).
- **Trainers** (`1`) ──< **Attendance** (`N`, via `trainer_id`).
- **Training_Sessions** (`1`) ──< **Attendance** (`N`, optional link via `session_id` or date-based tracking).

### 4.2 Table Definitions

#### 1. `Admin`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Internal admin ID |
| `username` | TEXT | UNIQUE NOT NULL | Login username |
| `full_name` | TEXT | NOT NULL | Display name in top navbar |
| `password_hash` | TEXT | NOT NULL | Hashed via `werkzeug.security.generate_password_hash` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Record creation time |

#### 2. `Trainers`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Internal DB primary key |
| `trainer_code` | TEXT | UNIQUE NOT NULL | Human-readable Trainer ID (e.g., `TRN-001`) |
| `full_name` | TEXT | NOT NULL | Trainer full name |
| `email` | TEXT | UNIQUE NOT NULL | Contact email |
| `phone` | TEXT | NOT NULL | Contact phone number |
| `qualification` | TEXT | NOT NULL | Highest academic/professional qualification |
| `specialization` | TEXT | NOT NULL | Primary subject area (e.g., Cloud, Python, Soft Skills) |
| `years_experience` | INTEGER | NOT NULL DEFAULT 0 CHECK (`years_experience >= 0`) | Years of experience |
| `skills` | TEXT | NOT NULL | Comma-separated or descriptive skills list |
| `date_of_joining` | DATE | NOT NULL | ISO date (`YYYY-MM-DD`) |
| `employment_status` | TEXT | NOT NULL CHECK (`employment_status IN ('Active', 'Inactive')`) | Active / Inactive |
| `profile_description` | TEXT | | Bio / profile summary |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Used for recent activities |

#### 3. `Training_Programs`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Program ID |
| `program_name` | TEXT | NOT NULL | Title of the training program |
| `description` | TEXT | | Program overview |
| `trainer_id` | INTEGER | REFERENCES `Trainers(id)` ON DELETE SET NULL | Assigned trainer |
| `start_date` | DATE | NOT NULL | Program start date |
| `end_date` | DATE | NOT NULL | Program end date (`end_date >= start_date`) |
| `duration` | TEXT | NOT NULL | e.g., `"4 Weeks"` or `"40 Hours"` |
| `location` | TEXT | NOT NULL | Room, Campus, or Online |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Used for recent activities |

#### 4. `Training_Sessions`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Session ID |
| `program_id` | INTEGER | NOT NULL REFERENCES `Training_Programs(id)` ON DELETE CASCADE | Parent training program |
| `trainer_id` | INTEGER | NOT NULL REFERENCES `Trainers(id)` ON DELETE CASCADE | Assigned session trainer |
| `session_title` | TEXT | NOT NULL | Topic/module title |
| `session_date` | DATE | NOT NULL | ISO date (`YYYY-MM-DD`) |
| `start_time` | TIME | NOT NULL | 24h format (`HH:MM`) |
| `end_time` | TIME | NOT NULL | 24h format (`HH:MM`, `end_time > start_time`) |
| `status` | TEXT | NOT NULL DEFAULT 'Scheduled' CHECK (`status IN ('Scheduled', 'Completed', 'Cancelled')`) | Session status |
| `notes` | TEXT | | Optional session remarks |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Used for recent activities |

#### 5. `Attendance`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Attendance record ID |
| `trainer_id` | INTEGER | NOT NULL REFERENCES `Trainers(id)` ON DELETE CASCADE | Trainer reference |
| `session_id` | INTEGER | REFERENCES `Training_Sessions(id)` ON DELETE SET NULL | Optional linked session |
| `attendance_date` | DATE | NOT NULL | ISO date (`YYYY-MM-DD`) |
| `status` | TEXT | NOT NULL CHECK (`status IN ('Present', 'Absent', 'Leave')`) | Attendance state |
| `remarks` | TEXT | | Optional reason/note |
| `recorded_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Audit timestamp |
| **Constraint** | | `UNIQUE(trainer_id, attendance_date, session_id)` / application check | Prevents duplicate attendance entries for the same trainer/date/session |

---

## 5. User Interface & Design System

### 5.1 Color Palette & Visual Identity
| Token / Role | Color | Hex Code |
| :--- | :--- | :--- |
| **Primary (Sidebar, Headers, Primary Buttons)** | Navy Blue | `#0F2942` / `#1B3B5F` |
| **Accent / Active State** | Royal / Steel Blue | `#2563EB` |
| **Surface / Cards** | Pure White | `#FFFFFF` |
| **App Background** | Light Grey | `#F4F6F9` |
| **Borders & Dividers** | Soft Grey | `#E2E8F0` |
| **Text Primary** | Deep Slate | `#1E293B` |
| **Text Muted** | Slate Grey | `#64748B` |
| **Status Badges** | Bootstrap Semantic | Success (`#198754`), Warning (`#FFC107`), Danger (`#DC3545`), Secondary (`#6C757D`) |

### 5.2 Layout Architecture (`base.html`)
- **Fixed/Collapsible Left Sidebar** (`250px` on desktop, Bootstrap Offcanvas drawer on tablets/mobile):
  - Brand header ("TrainerHub Admin" with Bootstrap Icon).
  - Active-highlighted navigation links:
    1. Dashboard (`/dashboard`)
    2. Trainers (`/trainers`)
    3. Training Programs (`/training`)
    4. Schedules (`/schedules`)
    5. Attendance (`/attendance`)
    6. Reports (`/reports`)
    7. Logout (`/logout`)
- **Top Navigation Bar**:
  - Mobile sidebar toggle button.
  - Current page title / breadcrumb.
  - Logged-in admin badge and quick Logout button.
- **Flash Message Container**:
  - Dismissible Bootstrap alerts (`success`, `danger`, `warning`, `info`) for immediate user feedback on every action.
- **Empty State Handling**:
  - Every table renders a clean centered empty-state message with an actionable button when 0 records exist or filters match nothing.

---

## 6. Module-by-Module Implementation Plan

### Phase 1: Foundation, Database & Authentication
**Goal:** Establish project skeleton, SQLite schema, DB helpers, and secure admin login/logout.

- **Files:** `requirements.txt`, `database.py`, `models.py` (admin queries), `app.py` (auth routes & `@login_required`), `templates/base.html`, `templates/login.html`, `static/css/style.css`, `static/js/script.js`.
- **Routes:**
  - `GET /` → Redirects to `/dashboard` (if authenticated) or `/login`.
  - `GET, POST /login` → Validates credentials against `Admin` using `check_password_hash`, sets `session['admin_id']` and `session['admin_name']`.
  - `GET /logout` → Clears session and flashes confirmation.
- **Database Operations:**
  - `init_db()` creates all 5 tables if absent and seeds a default admin account (`admin` / `admin123` hashed, configurable via environment variables) if `Admin` table is empty.
- **Verification:**
  - Unauthenticated access to `/dashboard` redirects to `/login`.
  - Invalid login shows error alert; valid login opens dashboard; logout clears session.

---

### Phase 2: Dashboard Module
**Goal:** Provide an executive overview of platform metrics and recent activity.

- **Files:** `models.py` (dashboard aggregation queries), `app.py` (`/dashboard`), `templates/dashboard.html`.
- **Metrics & Views:**
  - **KPI Cards:** Total Trainers, Active Trainers, Inactive Trainers, Total Training Sessions, Upcoming Training Sessions (where `session_date >= today` and `status = 'Scheduled'`).
  - **Upcoming Training Sessions Table:** Next 5 scheduled sessions showing date, time, program, and trainer.
  - **Recent Activities Feed:** Combined chronological list of recently added trainers, programs, sessions, and attendance entries.
  - **Trainer Statistics:** Breakdown by specialization / employment status and top attendance rates rendered with Bootstrap tables and progress bars (no JS charting libraries).
- **Verification:**
  - Dashboard renders cleanly with empty DB (all counts `0`) and updates dynamically as records are added.

---

### Phase 3: Trainer Management Module
**Goal:** Full CRUD, search, and multi-criteria filtering for trainer profiles.

- **Files:** `models.py` (trainer CRUD + search/filter), `app.py` (`/trainers` routes), `templates/trainers.html`, `templates/add_trainer.html`, `templates/edit_trainer.html`.
- **Routes:**
  - `GET /trainers` → Supports query params `q` (search by name or `trainer_code`), `specialization`, and `status` (`Active`/`Inactive`).
  - `GET, POST /trainers/add` → Validates required fields, unique `trainer_code` and `email`, non-negative `years_experience`, inserts trainer.
  - `GET, POST /trainers/edit/<int:trainer_id>` → Pre-populates form, validates updates (excluding self for uniqueness), updates DB.
  - `POST /trainers/delete/<int:trainer_id>` → Deletes trainer via Bootstrap confirmation modal (with CSRF-safe POST form).
  - `GET /trainers/view/<int:trainer_id>` (or Bootstrap detail modal on `trainers.html`) → Displays full trainer profile description, skills, and assigned programs.
- **Verification:**
  - Create, edit, view, search by ID/name, filter by specialization/status, and delete trainers; verify duplicate email/ID returns clean error message.

---

### Phase 4: Training Program Management Module
**Goal:** Manage training programs, dates, duration, location, and assigned trainers.

- **Files:** `models.py` (training program CRUD + trainer join), `app.py` (`/training` routes), `templates/training.html`.
- **Routes:**
  - `GET /training` → Lists all programs with assigned trainer name, start/end dates, duration, location, and optional search/filter.
  - `POST /training/add` → Validates `end_date >= start_date`, valid `trainer_id` (if selected), creates program.
  - `POST /training/edit/<int:program_id>` → Updates program details and trainer assignment.
  - `POST /training/delete/<int:program_id>` → Deletes program (cascades associated sessions cleanly with confirmation modal warning).
- **UI Details:**
  - View Details modal, Add Program modal, Edit Program modal, and Delete Confirmation modal integrated cleanly with `script.js` or Jinja modals.
- **Verification:**
  - Add program, assign/reassign trainer, validate invalid date range (`end_date < start_date` blocked), update, and delete.

---

### Phase 5: Schedule Management Module
**Goal:** Manage session schedules, enforce conflict prevention, and separate upcoming vs. completed sessions.

- **Files:** `models.py` (session CRUD + conflict detection query), `app.py` (`/schedules` routes), `templates/schedules.html`.
- **Conflict Prevention Logic:**
  - When creating or editing a session for `trainer_id` on `session_date`, query existing non-cancelled sessions for that trainer on the same date where:
    `existing.start_time < new_end_time AND existing.end_time > new_start_time` (excluding `id` during edit).
  - If a conflict exists, reject the submission with a descriptive flash error naming the conflicting session and time range.
- **Routes:**
  - `GET /schedules` → Displays Upcoming Sessions (`session_date >= today` and `status == 'Scheduled'`) and Completed/Past Sessions, plus status/trainer filters.
  - `POST /schedules/add` → Validates time order (`end_time > start_time`), checks conflict, inserts session.
  - `POST /schedules/edit/<int:session_id>` → Validates time order, checks conflict, updates session/status (`Scheduled`, `Completed`, `Cancelled`).
  - `POST /schedules/delete/<int:session_id>` → Deletes session.
- **Verification:**
  - Creating overlapping sessions for the same trainer on the same date/time is blocked; non-overlapping or different-trainer sessions succeed; completed sessions appear in the completed view.

---

### Phase 6: Attendance Management Module
**Goal:** Track trainer attendance (`Present`, `Absent`, `Leave`), filter records, and calculate attendance percentages.

- **Files:** `models.py` (attendance CRUD, percentage aggregation, filtering), `app.py` (`/attendance` routes), `templates/attendance.html`.
- **Attendance Percentage Formula:**
  - `Attendance % = (COUNT(status == 'Present') / TOTAL_RECORDS_FOR_TRAINER) * 100` (rounded to 1 decimal place; `0.0%` if no records).
- **Routes:**
  - `GET /attendance` → Supports filtering by `trainer_id` and `date` (or date range); displays attendance summary table (Present/Absent/Leave counts + %) and detailed attendance history table.
  - `POST /attendance/mark` → Records attendance (`trainer_id`, optional `session_id`, `attendance_date`, `status`, `remarks`); prevents duplicate entries for the same trainer/date/session or allows clean update.
  - `POST /attendance/delete/<int:attendance_id>` → Removes an erroneous attendance record.
- **Verification:**
  - Mark Present, Absent, and Leave; verify percentage updates accurately; filter by trainer and date; confirm duplicate submission handling.

---

### Phase 7: Reports & CSV Export Module
**Goal:** Provide filterable operational reports and downloadable CSV exports across all core entities.

- **Files:** `models.py` (report queries), `app.py` (`/reports` and `/reports/export/<report_type>`), `templates/reports.html`.
- **Supported Report Types:**
  1. **Trainer Details Report** (`trainers`) — filterable by specialization and status.
  2. **Training Sessions Report** (`sessions`) — filterable by trainer, date range, and status.
  3. **Trainer Attendance Report** (`attendance`) — filterable by trainer and date range.
  4. **Trainer Performance Report** (`performance`) — aggregated view per trainer: assigned programs count, total/completed sessions count, attendance percentage, and employment status.
- **Routes:**
  - `GET /reports` → Renders active report tab (`type` query param) with filter controls and preview table.
  - `GET /reports/export/<report_type>` → Streams `text/csv` with `Content-Disposition: attachment; filename=<report_type>_report.csv` using Python's built-in `csv` and `io.StringIO` modules, honoring current filter query parameters.
- **Verification:**
  - Each report tab displays accurate filtered rows and exports valid CSV files opening cleanly in Excel/text editors.

---

### Phase 8: Error Handling, Polish & End-to-End QA
**Goal:** Ensure application stability, responsive layout, and complete adherence to functional requirements.

- **Error Handling (`app.py`):**
  - Custom `404 Not Found` and `500 Internal Server Error` handling with user-friendly feedback or redirect.
  - Catch `sqlite3.IntegrityError` and `ValueError` gracefully without exposing stack traces.
- **UI & Responsiveness Audit:**
  - Verify desktop (`>=1200px`), tablet (`768px`), and mobile (`375px`) layouts using Bootstrap 5 grid (`table-responsive`, collapsible sidebar).
  - Confirm every button, link, form, and modal performs a real backend action.
  - Confirm persistence by restarting the Flask server and verifying records remain intact in `trainer.db`.

---

## 7. Validation & Security Checklist

1. **Authentication & Authorization:**
   - Passwords hashed with `werkzeug.security.generate_password_hash` and verified with `check_password_hash`.
   - Strong `app.secret_key` loaded from environment variable with a safe development fallback.
   - `@login_required` decorator applied to all administrative and export routes.
2. **Database Safety:**
   - Parameterized SQL queries (`?` placeholders) exclusively — zero string interpolation of user input in SQL.
   - Foreign keys enabled per connection (`PRAGMA foreign_keys = ON`).
3. **Input Validation:**
   - Required field checks, email format validation, integer bounds (`years_experience >= 0`), date range validation (`end_date >= start_date`), time range validation (`end_time > start_time`), and enum checks (`Active`/`Inactive`, `Present`/`Absent`/`Leave`).

---

## 8. Local Setup & Execution Commands

Once implemented inside `trainer_management/`, the application will be run locally using:

```bash
# 1. Navigate to the project directory
cd trainer_management

# 2. Create and activate a Python virtual environment
python -m venv venv
# Windows (PowerShell / CMD):
venv\Scripts\activate
# macOS / Linux:
# source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the Flask application (automatically initializes trainer.db on startup)
python app.py
```

Default access URL: `http://127.0.0.1:5000`
