"""Initial recruiting-platform core for the existing Telegram bot.

The recruiting data store is separate from the legacy VK finder database.
Set PLATFORM_DB_PATH to a persistent disk path in production.
"""
import os
import sqlite3
from pathlib import Path
from flask import Blueprint, jsonify, request

platform_bp = Blueprint("platform", __name__, url_prefix="/platform")


def _db_path():
    path = Path(os.environ.get("PLATFORM_DB_PATH", "./data/platform.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


def connect():
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_platform_db():
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS platform_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel TEXT NOT NULL,
            channel_user_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'candidate'
                CHECK(role IN ('candidate','employer','admin')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(channel, channel_user_id)
        );
        CREATE TABLE IF NOT EXISTS candidate_profiles (
            user_id INTEGER PRIMARY KEY REFERENCES platform_users(id) ON DELETE CASCADE,
            display_name TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL DEFAULT '',
            desired_salary_min INTEGER,
            employment_type TEXT NOT NULL DEFAULT '',
            experience_text TEXT NOT NULL DEFAULT '',
            skills_text TEXT NOT NULL DEFAULT '',
            visibility TEXT NOT NULL DEFAULT 'private'
                CHECK(visibility IN ('private','employers')),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS employer_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE REFERENCES platform_users(id) ON DELETE CASCADE,
            company_name TEXT NOT NULL,
            contact_name TEXT NOT NULL DEFAULT '',
            verification_status TEXT NOT NULL DEFAULT 'pending'
                CHECK(verification_status IN ('pending','verified','rejected')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS vacancies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employer_id INTEGER REFERENCES employer_profiles(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL DEFAULT '',
            salary_min INTEGER,
            salary_max INTEGER,
            employment_type TEXT NOT NULL DEFAULT '',
            schedule TEXT NOT NULL DEFAULT '',
            contact_method TEXT NOT NULL DEFAULT 'platform',
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK(status IN ('draft','pending','active','paused','closed','rejected')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vacancy_id INTEGER NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
            candidate_user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            message TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'new'
                CHECK(status IN ('new','viewed','interview','rejected','hired','withdrawn')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(vacancy_id, candidate_user_id)
        );
        CREATE TABLE IF NOT EXISTS moderation_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_user_id INTEGER REFERENCES platform_users(id) ON DELETE SET NULL,
            entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_vacancies_status_city ON vacancies(status, city);
        CREATE INDEX IF NOT EXISTS idx_applications_vacancy ON applications(vacancy_id, status);
        """)


def list_active_vacancies(city="", limit=10):
    limit = max(1, min(int(limit), 50))
    with connect() as conn:
        if city:
            rows = conn.execute(
                """SELECT id, title, city, salary_min, salary_max,
                          employment_type, schedule, created_at
                   FROM vacancies WHERE status='active' AND city LIKE ?
                   ORDER BY created_at DESC LIMIT ?""",
                (f"%{city[:100]}%", limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT id, title, city, salary_min, salary_max,
                          employment_type, schedule, created_at
                   FROM vacancies WHERE status='active'
                   ORDER BY created_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
    return [dict(row) for row in rows]


@platform_bp.get("/health")
def platform_health():
    try:
        init_platform_db()
        with connect() as conn:
            conn.execute("SELECT 1").fetchone()
        return jsonify({"ok": True, "service": "rabota-platform-core"})
    except Exception:
        return jsonify({"ok": False, "error": "database_unavailable"}), 503


@platform_bp.get("/vacancies")
def public_vacancies():
    city = request.args.get("city", "").strip()
    try:
        limit = int(request.args.get("limit", "10"))
    except ValueError:
        return jsonify({"error": "limit_must_be_integer"}), 400
    return jsonify({"items": list_active_vacancies(city, limit)})


init_platform_db()
