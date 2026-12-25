"""Recruiting platform core for the existing Telegram bot.

Candidate/employer writes are accepted only from a Telegram update handled by
the bot. Public HTTP routes are read-only. Vacancies stay pending until an
administrator approves them.
"""
import os
import json
import sqlite3
import re
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Blueprint, jsonify, request

platform_bp = Blueprint("platform", __name__, url_prefix="/platform")


def _db_path():
    path = Path(os.environ.get("PLATFORM_DB_PATH", "./data/platform.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class PostgresConnection:
    """Small DB-API adapter so the platform can keep its existing query layer."""
    def __init__(self, url):
        self.raw = psycopg2.connect(url, cursor_factory=RealDictCursor)

    def execute(self, sql, params=None):
        statement = sql.strip()
        ignore_insert = statement.upper().startswith("INSERT OR IGNORE")
        if ignore_insert:
            statement = re.sub(r"^INSERT OR IGNORE", "INSERT", statement, flags=re.I)
            statement = statement.rstrip(";") + " ON CONFLICT DO NOTHING"
        statement = statement.replace("?", "%s")
        cursor = self.raw.cursor()
        cursor.execute(statement, params or ())
        return cursor

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self.raw.commit()
            else:
                self.raw.rollback()
        finally:
            self.raw.close()


def connect():
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url:
        return PostgresConnection(database_url)
    conn = sqlite3.connect(_db_path(), factory=ClosingConnection)
    conn.row_factory = sqlite3.Row
    # SQLite LOWER() handles ASCII only; casefold gives correct Russian search matching.
    conn.create_function("LOWER", 1, lambda value: str(value).casefold() if value is not None else None)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_platform_db():
    schema = """
        CREATE TABLE IF NOT EXISTS onboarding_flows (
            channel TEXT NOT NULL,
            channel_user_id TEXT NOT NULL,
            flow_type TEXT NOT NULL,
            step INTEGER NOT NULL DEFAULT 0,
            payload TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(channel, channel_user_id)
        );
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
        """
    if os.environ.get("DATABASE_URL", "").strip():
        schema = schema.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
        schema = schema.replace("INTEGER PRIMARY KEY REFERENCES", "BIGINT PRIMARY KEY REFERENCES")
        schema = schema.replace("INTEGER NOT NULL UNIQUE REFERENCES", "BIGINT NOT NULL UNIQUE REFERENCES")
        schema = schema.replace("INTEGER NOT NULL REFERENCES", "BIGINT NOT NULL REFERENCES")
        schema = schema.replace("INTEGER REFERENCES", "BIGINT REFERENCES")
    with connect() as conn:
        conn.executescript(schema)


def get_or_create_user(channel, channel_user_id, role="candidate"):
    with connect() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO platform_users(channel, channel_user_id, role)
               VALUES (?, ?, ?)""",
            (channel, str(channel_user_id), role),
        )
        return conn.execute(
            "SELECT * FROM platform_users WHERE channel=? AND channel_user_id=?",
            (channel, str(channel_user_id)),
        ).fetchone()


def save_candidate(channel_user_id, name, city, salary_min=None, skills="", experience=""):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        conn.execute(
            """INSERT INTO candidate_profiles
               (user_id, display_name, city, desired_salary_min, skills_text, experience_text, visibility, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'private', CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 display_name=excluded.display_name, city=excluded.city,
                 desired_salary_min=excluded.desired_salary_min,
                 skills_text=excluded.skills_text, experience_text=excluded.experience_text,
                 updated_at=CURRENT_TIMESTAMP""",
            (user["id"], name[:120], city[:120], salary_min, skills[:2000], experience[:2000]),
        )
    return user["id"]


def save_employer(channel_user_id, company_name, contact_name=""):
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        conn.execute(
            """INSERT INTO employer_profiles(user_id, company_name, contact_name)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 company_name=excluded.company_name, contact_name=excluded.contact_name""",
            (user["id"], company_name[:180], contact_name[:120]),
        )
        return conn.execute(
            "SELECT * FROM employer_profiles WHERE user_id=?", (user["id"],)
        ).fetchone()["id"]


def create_vacancy(channel_user_id, title, city, description, salary_min=None, salary_max=None):
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        employer = conn.execute(
            "SELECT * FROM employer_profiles WHERE user_id=?", (user["id"],)
        ).fetchone()
        if not employer:
            raise ValueError("Сначала зарегистрируйте работодателя командой /employer.")
        cur = conn.execute(
            """INSERT INTO vacancies
               (employer_id, title, city, description, salary_min, salary_max, status)
               VALUES (?, ?, ?, ?, ?, ?, 'pending') RETURNING id""",
            (employer["id"], title[:180], city[:120], description[:4000], salary_min, salary_max),
        )
        return cur.fetchone()["id"]


def apply_to_vacancy(channel_user_id, vacancy_id, message=""):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        candidate = conn.execute(
            "SELECT 1 FROM candidate_profiles WHERE user_id=?", (user["id"],)
        ).fetchone()
        if not candidate:
            raise ValueError("Сначала создайте анкету командой /candidate.")
        vacancy = conn.execute(
            "SELECT status FROM vacancies WHERE id=?", (vacancy_id,)
        ).fetchone()
        if not vacancy or vacancy["status"] != "active":
            raise ValueError("Вакансия не найдена или уже недоступна.")
        try:
            cur = conn.execute(
                """INSERT INTO applications(vacancy_id, candidate_user_id, message)
                   VALUES (?, ?, ?) RETURNING id""",
                (vacancy_id, user["id"], message[:1000]),
            )
        except (sqlite3.IntegrityError, psycopg2.IntegrityError):
            raise ValueError("Вы уже откликались на эту вакансию.")
        return cur.fetchone()["id"]


def moderate_vacancy(admin_channel_user_id, vacancy_id, decision):
    if decision not in ("active", "rejected"):
        raise ValueError("Недопустимое решение модерации.")
    admin = get_or_create_user("telegram", admin_channel_user_id, "admin")
    if admin["role"] != "admin":
        with connect() as conn:
            conn.execute(
                "UPDATE platform_users SET role='admin' WHERE id=?", (admin["id"],)
            )
    with connect() as conn:
        row = conn.execute(
            """SELECT v.id, e.verification_status
               FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.id=? AND v.status='pending'""",
            (vacancy_id,),
        ).fetchone()
        if not row:
            raise ValueError("Ожидающая вакансия не найдена.")
        if decision == "active" and row["verification_status"] != "verified":
            raise ValueError("Сначала подтвердите работодателя: /verify ID.")
        conn.execute(
            "UPDATE vacancies SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (decision, vacancy_id),
        )
        conn.execute(
            """INSERT INTO moderation_events(actor_user_id, entity_type, entity_id, action)
               VALUES (?, 'vacancy', ?, ?)""",
            (admin["id"], vacancy_id, decision),
        )


def verify_employer(admin_channel_user_id, employer_id):
    admin = get_or_create_user("telegram", admin_channel_user_id, "admin")
    with connect() as conn:
        conn.execute("UPDATE platform_users SET role='admin' WHERE id=?", (admin["id"],))
        row = conn.execute(
            """SELECT u.channel_user_id
               FROM employer_profiles e JOIN platform_users u ON u.id=e.user_id
               WHERE e.id=? AND u.channel='telegram'""",
            (employer_id,),
        ).fetchone()
        if not row:
            raise ValueError("Работодатель не найден.")
        conn.execute(
            "UPDATE employer_profiles SET verification_status='verified' WHERE id=?",
            (employer_id,),
        )
        conn.execute(
            """INSERT INTO moderation_events(actor_user_id, entity_type, entity_id, action)
               VALUES (?, 'employer', ?, 'verified')""",
            (admin["id"], employer_id),
        )
        return str(row["channel_user_id"])


def moderation_queue():
    with connect() as conn:
        rows = conn.execute(
            """SELECT v.id, v.title, v.city, e.id AS employer_id, e.company_name, e.verification_status
               FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.status='pending' ORDER BY v.created_at ASC LIMIT 50"""
        ).fetchall()
    return [dict(row) for row in rows]


def employer_review_queue():
    with connect() as conn:
        rows = conn.execute(
            """SELECT e.id, e.company_name, e.contact_name, e.verification_status,
                      u.channel_user_id
               FROM employer_profiles e
               JOIN platform_users u ON u.id=e.user_id
               WHERE e.verification_status='pending'
               ORDER BY e.created_at ASC LIMIT 100"""
        ).fetchall()
    return [dict(row) for row in rows]


def reject_employer(admin_channel_user_id, employer_id):
    admin = get_or_create_user("telegram", admin_channel_user_id, "admin")
    with connect() as conn:
        conn.execute("UPDATE platform_users SET role='admin' WHERE id=?", (admin["id"],))
        row = conn.execute(
            """SELECT u.channel_user_id
               FROM employer_profiles e JOIN platform_users u ON u.id=e.user_id
               WHERE e.id=? AND e.verification_status='pending' AND u.channel='telegram'""",
            (employer_id,),
        ).fetchone()
        if not row:
            raise ValueError("Ожидающая заявка работодателя не найдена.")
        conn.execute(
            "UPDATE employer_profiles SET verification_status='rejected' WHERE id=?",
            (employer_id,),
        )
        conn.execute(
            """INSERT INTO moderation_events(actor_user_id, entity_type, entity_id, action)
               VALUES (?, 'employer', ?, 'rejected')""",
            (admin["id"], employer_id),
        )
        return str(row["channel_user_id"])


def list_active_vacancies(city="", limit=10, query="", salary_from=None):
    """Search only approved vacancies; all filters are optional and parameterized."""
    limit = max(1, min(int(limit), 50))
    conditions = ["status='active'"]
    params = []
    if city:
        conditions.append("LOWER(v.city) LIKE LOWER(?)")
        params.append(f"%{city[:100]}%")
    if query:
        conditions.append("(LOWER(v.title) LIKE LOWER(?) OR LOWER(v.description) LIKE LOWER(?))")
        needle = f"%{query[:120]}%"
        params.extend([needle, needle])
    if salary_from is not None:
        conditions.append("(v.salary_max IS NOT NULL AND v.salary_max >= ?)")
        params.append(max(0, int(salary_from)))
    sql = (
        "SELECT v.id, v.title, v.city, v.salary_min, v.salary_max, v.description, v.created_at, "
        "e.company_name, e.verification_status "
        "FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id "
        "WHERE " + " AND ".join(conditions).replace("status='active'", "v.status='active'") +
        " ORDER BY v.created_at DESC LIMIT ?"
    )
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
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
    city = request.args.get("city", "").strip()[:100]
    query = request.args.get("q", "").strip()[:120]
    raw_salary = request.args.get("salary_from", "").strip()
    try:
        limit = int(request.args.get("limit", "10"))
    except ValueError:
        return jsonify({"error": "limit_must_be_integer"}), 400
    salary_from = None
    if raw_salary:
        try:
            salary_from = max(0, min(int(raw_salary), 100000000))
        except ValueError:
            return jsonify({"error": "salary_from_must_be_integer"}), 400
    items = list_active_vacancies(
        city=city, query=query, salary_from=salary_from, limit=limit
    )
    return jsonify({"items": items, "filters": {
        "city": city, "q": query, "salary_from": salary_from
    }})


init_platform_db()


def employer_applications(channel_user_id):
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        rows = conn.execute(
            """SELECT a.id, a.status, a.message, a.created_at, v.title,
                      c.display_name, c.city, c.skills_text, c.experience_text
               FROM applications a
               JOIN vacancies v ON v.id=a.vacancy_id
               JOIN employer_profiles e ON e.id=v.employer_id
               JOIN candidate_profiles c ON c.user_id=a.candidate_user_id
               WHERE e.user_id=?
               ORDER BY a.created_at DESC LIMIT 50""",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


def candidate_applications(channel_user_id):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        rows = conn.execute(
            """SELECT a.id, a.status, a.created_at, v.title, v.city
               FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
               WHERE a.candidate_user_id=?
               ORDER BY a.created_at DESC LIMIT 50""",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


def withdraw_application(channel_user_id, application_id):
    """Allow a candidate to withdraw only their own still-open application."""
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        row = conn.execute(
            """SELECT a.status, v.title, eu.channel_user_id
               FROM applications a
               JOIN vacancies v ON v.id=a.vacancy_id
               JOIN employer_profiles e ON e.id=v.employer_id
               JOIN platform_users eu ON eu.id=e.user_id
               WHERE a.id=? AND a.candidate_user_id=? AND eu.channel='telegram'""",
            (application_id, user["id"]),
        ).fetchone()
        if not row:
            raise ValueError("Отклик не найден в вашем кабинете.")
        if row["status"] in ("rejected", "hired", "withdrawn"):
            raise ValueError("Этот отклик уже завершён — отозвать его нельзя.")
        conn.execute(
            "UPDATE applications SET status='withdrawn' WHERE id=? AND candidate_user_id=?",
            (application_id, user["id"]),
        )
        return {"channel_user_id": row["channel_user_id"], "title": row["title"]}


def update_application_status(channel_user_id, application_id, status):
    allowed = {"viewed", "interview", "rejected", "hired"}
    if status not in allowed:
        raise ValueError("Допустимые статусы: viewed, interview, rejected, hired.")
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        row = conn.execute(
            """SELECT a.candidate_user_id, cu.channel_user_id
               FROM applications a
               JOIN vacancies v ON v.id=a.vacancy_id
               JOIN employer_profiles e ON e.id=v.employer_id
               JOIN platform_users cu ON cu.id=a.candidate_user_id
               WHERE a.id=? AND e.user_id=? AND cu.channel='telegram'""",
            (application_id, user["id"]),
        ).fetchone()
        if not row:
            raise ValueError("Отклик не найден в вакансиях вашей компании.")
        conn.execute(
            "UPDATE applications SET status=? WHERE id=?",
            (status, application_id),
        )
        return row["channel_user_id"]


def application_employer_recipient(application_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT eu.channel_user_id, v.title
               FROM applications a
               JOIN vacancies v ON v.id=a.vacancy_id
               JOIN employer_profiles e ON e.id=v.employer_id
               JOIN platform_users eu ON eu.id=e.user_id
               WHERE a.id=? AND eu.channel='telegram'""",
            (application_id,),
        ).fetchone()
    return dict(row) if row else None


def delete_candidate_profile(channel_user_id):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        conn.execute(
            "DELETE FROM applications WHERE candidate_user_id=?",
            (user["id"],),
        )
        conn.execute(
            "DELETE FROM candidate_profiles WHERE user_id=?",
            (user["id"],),
        )


def set_onboarding_flow(channel_user_id, flow_type, step=0, payload=None):
    if flow_type not in {"candidate", "employer", "vacancy"}:
        raise ValueError("Неизвестный тип анкеты.")
    with connect() as conn:
        conn.execute(
            """INSERT INTO onboarding_flows(channel, channel_user_id, flow_type, step, payload, updated_at)
               VALUES ('telegram', ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(channel, channel_user_id) DO UPDATE SET
                 flow_type=excluded.flow_type, step=excluded.step,
                 payload=excluded.payload, updated_at=CURRENT_TIMESTAMP""",
            (str(channel_user_id), flow_type, int(step), json.dumps(payload or {}, ensure_ascii=False)),
        )


def get_onboarding_flow(channel_user_id):
    with connect() as conn:
        row = conn.execute(
            "SELECT flow_type, step, payload FROM onboarding_flows WHERE channel='telegram' AND channel_user_id=?",
            (str(channel_user_id),),
        ).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"])
    except (TypeError, ValueError):
        payload = {}
    return {"flow_type": row["flow_type"], "step": row["step"], "payload": payload}


def clear_onboarding_flow(channel_user_id):
    with connect() as conn:
        conn.execute(
            "DELETE FROM onboarding_flows WHERE channel='telegram' AND channel_user_id=?",
            (str(channel_user_id),),
        )


def set_candidate_visibility(channel_user_id, visibility):
    if visibility not in {"private", "employers"}:
        raise ValueError("Выберите private или employers.")
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        cur = conn.execute(
            "UPDATE candidate_profiles SET visibility=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?",
            (visibility, user["id"]),
        )
        if not cur.rowcount:
            raise ValueError("Сначала создайте анкету соискателя командой /candidate.")
    return visibility


def candidate_dashboard(channel_user_id):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        profile = conn.execute(
            """SELECT display_name, city, desired_salary_min, skills_text,
                      experience_text, visibility, updated_at
               FROM candidate_profiles WHERE user_id=?""",
            (user["id"],),
        ).fetchone()
        counts = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN status='new' THEN 1 ELSE 0 END) AS new_count,
                      SUM(CASE WHEN status='interview' THEN 1 ELSE 0 END) AS interview_count
               FROM applications WHERE candidate_user_id=?""",
            (user["id"],),
        ).fetchone()
    return {"profile": dict(profile) if profile else None, "applications": dict(counts)}


def employer_dashboard(channel_user_id):
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        employer = conn.execute(
            """SELECT id, company_name, contact_name, verification_status
               FROM employer_profiles WHERE user_id=?""",
            (user["id"],),
        ).fetchone()
        if not employer:
            return {"employer": None, "vacancies": {}, "applications": 0}
        counts = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active_count,
                      SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending_count,
                      SUM(CASE WHEN status='paused' THEN 1 ELSE 0 END) AS paused_count,
                      SUM(CASE WHEN status='closed' THEN 1 ELSE 0 END) AS closed_count
               FROM vacancies WHERE employer_id=?""",
            (employer["id"],),
        ).fetchone()
        applications = conn.execute(
            """SELECT COUNT(*) AS application_count FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
               WHERE v.employer_id=?""",
            (employer["id"],),
        ).fetchone()["application_count"]
    return {"employer": dict(employer), "vacancies": dict(counts), "applications": applications}


def employer_vacancies(channel_user_id, limit=30):
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        rows = conn.execute(
            """SELECT v.id, v.title, v.city, v.status, v.salary_min, v.salary_max,
                      COUNT(a.id) AS applications
               FROM vacancies v JOIN employer_profiles e ON e.id=v.employer_id
               LEFT JOIN applications a ON a.vacancy_id=v.id
               WHERE e.user_id=?
               GROUP BY v.id ORDER BY v.created_at DESC LIMIT ?""",
            (user["id"], max(1, min(int(limit), 50))),
        ).fetchall()
    return [dict(row) for row in rows]


def search_visible_candidates(employer_channel_user_id, city="", limit=20):
    user = get_or_create_user("telegram", employer_channel_user_id, "employer")
    with connect() as conn:
        employer = conn.execute(
            "SELECT verification_status FROM employer_profiles WHERE user_id=?",
            (user["id"],),
        ).fetchone()
        if not employer or employer["verification_status"] != "verified":
            raise ValueError("Поиск анкет доступен только подтверждённым работодателям.")
        if city:
            rows = conn.execute(
                """SELECT cp.display_name, cp.city, cp.desired_salary_min,
                          cp.skills_text, cp.experience_text
                   FROM candidate_profiles cp JOIN platform_users u ON u.id=cp.user_id
                   WHERE cp.visibility='employers' AND cp.city LIKE ?
                   ORDER BY cp.updated_at DESC LIMIT ?""",
                (f"%{city[:100]}%", max(1, min(int(limit), 30))),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT cp.display_name, cp.city, cp.desired_salary_min,
                          cp.skills_text, cp.experience_text
                   FROM candidate_profiles cp JOIN platform_users u ON u.id=cp.user_id
                   WHERE cp.visibility='employers'
                   ORDER BY cp.updated_at DESC LIMIT ?""",
                (max(1, min(int(limit), 30)),),
            ).fetchall()
    return [dict(row) for row in rows]
