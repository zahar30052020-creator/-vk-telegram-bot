"""Recruiting platform core for the existing Telegram bot.

Candidate/employer writes are accepted only from a Telegram update handled by
the bot. Public HTTP routes are read-only. Vacancies stay pending until an
administrator approves them.
"""
import os
import json
import sqlite3
import re
import hashlib
import secrets
import hmac
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Blueprint, jsonify, request

platform_bp = Blueprint("platform", __name__, url_prefix="/platform")

CANDIDATE_PROFESSIONS = (
    "Администратор",
    "Администратор офиса",
    "Офис-менеджер",
    "Секретарь",
    "Помощник руководителя",
    "Делопроизводитель",
    "Оператор ПК",
    "Оператор call-центра",
    "Специалист службы поддержки",
    "Оператор контактного центра",
    "HR-специалист",
    "Рекрутер",
    "Менеджер по персоналу",
    "Бухгалтер",
    "Главный бухгалтер",
    "Экономист",
    "Финансовый аналитик",
    "Кассир-бухгалтер",
    "Юрист",
    "Юрисконсульт",
    "Менеджер по продажам",
    "Менеджер по работе с клиентами",
    "Менеджер по закупкам",
    "Менеджер проектов",
    "Продуктовый менеджер",
    "Менеджер маркетплейсов",
    "Менеджер по логистике",
    "Логист",
    "Диспетчер",
    "Специалист по тендерам",
    "Маркетолог",
    "Интернет-маркетолог",
    "SMM-специалист",
    "Контент-менеджер",
    "Копирайтер",
    "Графический дизайнер",
    "UX/UI-дизайнер",
    "Веб-дизайнер",
    "Аналитик данных",
    "Бизнес-аналитик",
    "Программист",
    "Frontend-разработчик",
    "Backend-разработчик",
    "Тестировщик ПО",
    "Системный администратор",
    "IT-специалист",
    "Специалист технической поддержки",
    "Инженер-программист",
    "Врач-терапевт",
    "Врач общей практики",
    "Врач-стоматолог",
    "Медицинская сестра",
    "Фельдшер",
    "Фармацевт",
    "Провизор",
    "Санитар",
    "Лаборант",
    "Массажист",
    "Учитель",
    "Воспитатель",
    "Преподаватель",
    "Педагог дополнительного образования",
    "Методист",
    "Репетитор",
    "Водитель",
    "Водитель категории B",
    "Водитель категории C",
    "Водитель категории D",
    "Водитель категории E",
    "Водитель-экспедитор",
    "Водитель такси",
    "Курьер",
    "Кладовщик",
    "Комплектовщик заказов",
    "Грузчик",
    "Автослесарь",
    "Автомеханик",
    "Автоэлектрик",
    "Механик",
    "Оператор станков с ЧПУ",
    "Наладчик оборудования",
    "Машинист экскаватора",
    "Машинист погрузчика",
    "Тракторист",
    "Водитель погрузчика",
    "Электрик",
    "Электромонтажник",
    "Сварщик",
    "Слесарь",
    "Токарь",
    "Фрезеровщик",
    "Инженер",
    "Инженер-механик",
    "Инженер-строитель",
    "Мастер участка",
    "Прораб",
    "Строитель",
    "Монтажник",
    "Штукатур",
    "Маляр",
    "Плиточник",
    "Охранник",
    "Контролёр",
    "Специалист по безопасности",
    "Военнослужащий",
    "Специалист силовых структур",
    "Продавец-консультант",
    "Продавец-кассир",
    "Продавец продуктов",
    "Кассир",
    "Товаровед",
    "Мерчендайзер",
    "Повар",
    "Повар-универсал",
    "Шеф-повар",
    "Су-шеф",
    "Помощник повара",
    "Повар горячего цеха",
    "Повар холодного цеха",
    "Повар-заготовщик",
    "Пиццамейкер",
    "Сушист",
    "Мясник",
    "Обвальщик мяса",
    "Технолог пищевого производства",
    "Кухонный работник",
    "Мойщик посуды",
    "Пекарь-кондитер",
    "Пекарь",
    "Кондитер",
    "Официант",
    "Официант-кассир",
    "Бармен",
    "Бариста",
    "Хостес",
    "Кассир ресторана",
    "Управляющий рестораном",
    "Управляющий кафе",
    "Администратор ресторана",
    "Администратор гостиницы",
    "Горничная",
    "Уборщик помещений",
    "Няня",
    "Домработница",
    "Парикмахер",
    "Мастер маникюра",
    "Косметолог",
    "Тренер",
    "Фитнес-инструктор",
    "Агроном",
    "Ветеринарный врач",
    "Работник сельского хозяйства",
    "Рабочий на производство",
    "Оператор производственной линии",
    "Сборщик",
    "Упаковщик",
    "Разнорабочий",
    "Начинающий специалист",
    "Не определился с профессией",
)


CANDIDATE_POPULAR_PROFESSIONS = (
    "Администратор",
    "Менеджер по продажам",
    "Водитель",
    "Продавец-консультант",
    "Бухгалтер",
    "Курьер",
    "Кладовщик",
    "Повар",
    "Уборщик помещений",
    "Оператор call-центра",
    "Медицинская сестра",
    "Электрик",
)


def search_candidate_professions(query="", limit=12):
    """Return selectable profession titles plus real titles used by active vacancies."""
    query = (query or "").strip()[:80]
    limit = max(1, min(int(limit), 20))
    needle = query.casefold()
    if needle:
        matches = [title for title in CANDIDATE_PROFESSIONS if needle in title.casefold()]
        curated = sorted(matches, key=lambda title: (not title.casefold().startswith(needle), title.casefold()))
    else:
        popular = list(CANDIDATE_POPULAR_PROFESSIONS)
        curated = popular + [title for title in CANDIDATE_PROFESSIONS if title not in popular]
    live_titles = []
    if len(query) >= 2:
        with connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT title FROM vacancies WHERE status='active' AND LOWER(title) LIKE LOWER(?) ORDER BY title LIMIT ?",
                (f"%{query}%", limit),
            ).fetchall()
        live_titles = [str(row["title"]) for row in rows if row["title"]]
    combined = []
    seen = set()
    for title in curated + live_titles:
        key = title.casefold()
        if key not in seen:
            seen.add(key)
            combined.append(title)
        if len(combined) >= limit:
            break
    return combined


def is_valid_candidate_profession(title):
    title = (title or "").strip()[:180]
    if title in CANDIDATE_PROFESSIONS:
        return True
    if not title:
        return False
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM vacancies WHERE status='active' AND LOWER(title)=LOWER(?) LIMIT 1",
            (title,),
        ).fetchone()
    return bool(row)


CANDIDATE_PROFESSION_AREAS = (
    "Автомобильный бизнес",
    "Административный персонал",
    "Банки, инвестиции, лизинг",
    "Безопасность",
    "Высший и средний менеджмент",
    "Добыча сырья",
    "Домашний, обслуживающий персонал",
    "Закупки",
    "Информационные технологии",
    "Искусство, развлечения, массмедиа",
    "Маркетинг, реклама, PR",
    "Медицина, фармацевтика",
    "Наука, образование",
    "Производство, сервисное обслуживание",
    "Продажи, обслуживание клиентов",
    "Рабочий персонал",
    "Розничная торговля",
    "Сельское хозяйство",
    "Спортивные клубы, фитнес, салоны красоты",
    "Страхование",
    "Стратегия, инвестиции, консалтинг",
    "Строительство, недвижимость",
    "Транспорт, логистика, перевозки",
    "Туризм, гостиницы, рестораны",
    "Управление персоналом, тренинги",
    "Финансы, бухгалтерия",
    "Юристы",
    "Другое",
    "Военная служба и силовые структуры",
    "Продуктовый ритейл",
)




def candidate_profession_area(title):
    """Map a selected job title to the site's broad professional area."""
    value = (title or "").casefold()
    rules = (
        (("военнослуж", "силовых структур"), "Военная служба и силовые структуры"),
        (("охранник", "контролёр", "безопасност"), "Безопасность"),
        (("врач", "медицин", "фельдшер", "фармацевт", "провизор", "санитар", "лаборант", "массажист"), "Медицина, фармацевтика"),
        (("учитель", "воспитатель", "преподаватель", "педагог", "методист", "репетитор"), "Наука, образование"),
        (("водител", "курьер", "экспедитор", "логист", "диспетчер", "кладовщик", "комплектовщик"), "Транспорт, логистика, перевозки"),
        (("электрик", "электромонтаж", "сварщик", "слесарь", "токарь", "фрезеровщик", "инженер", "прораб", "строител", "монтажник", "штукатур", "маляр", "плиточник", "сборщик", "упаковщик", "разнорабоч", "оператор производ"), "Рабочий персонал"),
        (("продавец продуктов",), "Продуктовый ритейл"),
        (("продавец", "кассир", "товаровед", "мерчендайзер"), "Розничная торговля"),
        (("повар", "пекарь", "кондитер", "официант", "бариста", "ресторан", "гостиниц", "горничн"), "Туризм, гостиницы, рестораны"),
        (("парикмахер", "маникюр", "косметолог", "тренер", "фитнес"), "Спортивные клубы, фитнес, салоны красоты"),
        (("няня", "домработниц", "уборщик помещений", "горничн"), "Домашний, обслуживающий персонал"),
        (("агроном", "ветеринар", "сельского хозяйств"), "Сельское хозяйство"),
        (("hr-", "рекрутер", "персоналу"), "Управление персоналом, тренинги"),
        (("бухгалтер", "экономист", "финансов", "кассир-бухгалтер"), "Финансы, бухгалтерия"),
        (("юрист", "юрисконсульт"), "Юристы"),
        (("закуп", "тендер"), "Закупки"),
        (("программист", "разработчик", "тестировщик", "системный администратор", "it-", "аналитик данных", "технической поддержки"), "Информационные технологии"),
        (("маркетолог", "smm", "контент", "копирайтер", "дизайнер"), "Маркетинг, реклама, PR"),
        (("менеджер по продажам", "клиент", "продав"), "Продажи, обслуживание клиентов"),
        (("администратор", "офис-менеджер", "секретарь", "помощник руководителя", "делопроизводитель", "оператор пк", "call-центра", "контактного центра", "службы поддержки"), "Административный персонал"),
        (("автомобиль", "автомеханик", "автослесарь"), "Автомобильный бизнес"),
    )
    for keywords, area in rules:
        if any(keyword in value for keyword in keywords):
            return area
    return "Другое"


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
        CREATE TABLE IF NOT EXISTS web_accounts (
            user_id INTEGER PRIMARY KEY REFERENCES platform_users(id) ON DELETE CASCADE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS web_auth_attempts (
            email TEXT PRIMARY KEY,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS ad_inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT NOT NULL,
            contact_name TEXT NOT NULL,
            contact_method TEXT NOT NULL,
            placement TEXT NOT NULL,
            budget TEXT NOT NULL DEFAULT '',
            message TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'new'
                CHECK(status IN ('new','contacted','closed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_ad_inquiries_status
            ON ad_inquiries(status, created_at);
        CREATE TABLE IF NOT EXISTS ad_campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            company_name TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
            destination_url TEXT NOT NULL,
            placement TEXT NOT NULL CHECK(placement IN ('website_banner','website_sidebar','telegram_post')),
            budget TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected','paused')),
            admin_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_ad_campaigns_user ON ad_campaigns(user_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_ad_campaigns_status ON ad_campaigns(status, created_at);
        CREATE TABLE IF NOT EXISTS user_bans (
            user_id INTEGER PRIMARY KEY REFERENCES platform_users(id) ON DELETE CASCADE,
            reason TEXT NOT NULL DEFAULT '',
            banned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            banned_by TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_user_bans_banned_at ON user_bans(banned_at);
        CREATE TABLE IF NOT EXISTS web_account_phones (
            user_id INTEGER PRIMARY KEY REFERENCES platform_users(id) ON DELETE CASCADE,
            phone_e164 TEXT NOT NULL UNIQUE,
            verified INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS registration_risk_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE REFERENCES platform_users(id) ON DELETE CASCADE,
            risk_score INTEGER NOT NULL DEFAULT 0,
            risk_level TEXT NOT NULL DEFAULT 'low',
            reasons TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','reviewed','dismissed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT,
            reviewed_by TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_registration_risk_queue ON registration_risk_cases(status, risk_score DESC, created_at);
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
        CREATE TABLE IF NOT EXISTS candidate_resume_details (
            user_id INTEGER PRIMARY KEY REFERENCES candidate_profiles(user_id) ON DELETE CASCADE,
            desired_position TEXT NOT NULL DEFAULT '',
            profession_area TEXT NOT NULL DEFAULT '',
            specialization TEXT NOT NULL DEFAULT '',
            photo_mime TEXT NOT NULL DEFAULT '',
            photo_data TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS candidate_desired_positions (
            user_id INTEGER NOT NULL REFERENCES candidate_profiles(user_id) ON DELETE CASCADE,
            position TEXT NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, position)
        );
        CREATE INDEX IF NOT EXISTS idx_candidate_desired_positions_position ON candidate_desired_positions(position, user_id);
        CREATE TABLE IF NOT EXISTS candidate_work_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES candidate_profiles(user_id) ON DELETE CASCADE,
            open_to_any INTEGER NOT NULL DEFAULT 0 CHECK(open_to_any IN (0,1))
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
        CREATE TABLE IF NOT EXISTS vacancy_freshness (
            vacancy_id INTEGER PRIMARY KEY REFERENCES vacancies(id) ON DELETE CASCADE,
            confirmed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS vacancy_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vacancy_id INTEGER NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
            reporter_user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            reason TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending','reviewed','dismissed','removed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(vacancy_id, reporter_user_id)
        );
        CREATE TABLE IF NOT EXISTS employer_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employer_id INTEGER NOT NULL REFERENCES employer_profiles(id) ON DELETE CASCADE,
            reviewer_user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            review_type TEXT NOT NULL CHECK(review_type IN ('work','interview')),
            job_title TEXT NOT NULL DEFAULT '',
            employment_period TEXT NOT NULL DEFAULT '',
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            pros TEXT NOT NULL,
            cons TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL,
            recommend INTEGER NOT NULL DEFAULT 0 CHECK(recommend IN (0,1)),
            review_year INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
            employer_response TEXT NOT NULL DEFAULT '',
            response_updated_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(reviewer_user_id, employer_id, review_type, review_year)
        );
        CREATE INDEX IF NOT EXISTS idx_employer_reviews_public
            ON employer_reviews(employer_id, status, created_at);
        CREATE INDEX IF NOT EXISTS idx_employer_reviews_moderation
            ON employer_reviews(status, created_at);
        CREATE INDEX IF NOT EXISTS idx_vacancy_reports_status ON vacancy_reports(status, created_at);
        CREATE TABLE IF NOT EXISTS saved_vacancies (
            user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            vacancy_id INTEGER NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, vacancy_id)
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
        CREATE TABLE IF NOT EXISTS application_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            sender_user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            read_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS candidate_invitations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vacancy_id INTEGER NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
            employer_user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            candidate_user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending','accepted','declined')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(vacancy_id, candidate_user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_candidate_invitations_candidate
            ON candidate_invitations(candidate_user_id, status, created_at);

        CREATE INDEX IF NOT EXISTS idx_application_messages_thread
            ON application_messages(application_id, created_at);
        CREATE TABLE IF NOT EXISTS saved_searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            query_text TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL DEFAULT '',
            salary_from INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_saved_searches_user ON saved_searches(user_id);
        CREATE TABLE IF NOT EXISTS user_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
            notification_type TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            target_url TEXT NOT NULL DEFAULT '/account',
            read_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_user_notifications_unread
            ON user_notifications(user_id, read_at, created_at);
        CREATE TABLE IF NOT EXISTS ai_drafts (
            user_id INTEGER PRIMARY KEY REFERENCES platform_users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK(role IN ('candidate','employer')),
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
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
        conn.execute("INSERT OR IGNORE INTO candidate_desired_positions(user_id, position, sort_order) SELECT user_id, desired_position, 0 FROM candidate_resume_details WHERE TRIM(desired_position)<>''")
        conn.execute("INSERT OR IGNORE INTO candidate_work_preferences(user_id, open_to_any) SELECT user_id, 0 FROM candidate_profiles")


def create_ad_inquiry(company_name, contact_name, contact_method, placement, budget="", message=""):
    company_name = (company_name or "").strip()[:180]
    contact_name = (contact_name or "").strip()[:120]
    contact_method = (contact_method or "").strip()[:180]
    placement = (placement or "").strip()[:80]
    budget = (budget or "").strip()[:120]
    message = (message or "").strip()[:1500]
    if not company_name or not contact_name or not contact_method or placement not in {"website", "telegram", "both", "vacancy"}:
        raise ValueError("Заполните компанию, контакт, способ связи и формат рекламы.")
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO ad_inquiries
               (company_name, contact_name, contact_method, placement, budget, message)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING id""",
            (company_name, contact_name, contact_method, placement, budget, message),
        )
        return cur.fetchone()["id"]


def create_ad_campaign(user_id, company_name, title, body, destination_url, placement, budget=""):
    company_name = (company_name or "").strip()[:180]
    title = (title or "").strip()[:100]
    body = (body or "").strip()[:500]
    destination_url = (destination_url or "").strip()[:500]
    placement = (placement or "").strip()[:40]
    budget = (budget or "").strip()[:120]
    parsed = urlparse(destination_url)
    if not company_name or not title or not destination_url or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Укажите компанию, заголовок и корректную ссылку с https:// или http://.")
    if placement not in {"website_banner", "website_sidebar", "telegram_post"}:
        raise ValueError("Выберите доступный формат размещения.")
    with connect() as conn:
        account = conn.execute("SELECT id FROM platform_users WHERE id=? AND channel='web'", (int(user_id),)).fetchone()
        if not account:
            raise ValueError("Войдите в аккаунт сайта.")
        cur = conn.execute(
            """INSERT INTO ad_campaigns (user_id, company_name, title, body, destination_url, placement, budget)
               VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id""",
            (int(user_id), company_name, title, body, destination_url, placement, budget),
        )
        return cur.fetchone()["id"]


def list_ad_campaigns(user_id):
    with connect() as conn:
        rows = conn.execute(
            """SELECT id, company_name, title, body, destination_url, placement, budget, status, admin_note, created_at
               FROM ad_campaigns WHERE user_id=? ORDER BY created_at DESC, id DESC""",
            (int(user_id),),
        ).fetchall()
    return [dict(row) for row in rows]


def list_pending_ad_campaigns(limit=30):
    with connect() as conn:
        rows = conn.execute(
            """SELECT id, company_name, title, body, destination_url, placement, budget
               FROM ad_campaigns WHERE status='pending' ORDER BY created_at ASC, id ASC LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [dict(row) for row in rows]


def moderate_ad_campaign(campaign_id, decision):
    if decision not in {"approved", "rejected"}:
        raise ValueError("Некорректное решение модерации.")
    with connect() as conn:
        cur = conn.execute(
            """UPDATE ad_campaigns SET status=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='pending'""", (decision, int(campaign_id))
        )
        if cur.rowcount != 1:
            raise ValueError("Заявка не найдена или уже обработана.")


def set_ad_campaign_status(user_id, campaign_id):
    with connect() as conn:
        cur = conn.execute(
            """UPDATE ad_campaigns SET status='paused', updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND user_id=? AND status='approved'""", (int(campaign_id), int(user_id))
        )
        if cur.rowcount != 1:
            raise ValueError("Активное размещение не найдено.")


def is_user_banned(user_id):
    with connect() as conn:
        row = conn.execute("SELECT user_id FROM user_bans WHERE user_id=?", (int(user_id),)).fetchone()
    return bool(row)


def list_platform_users(limit=30):
    with connect() as conn:
        rows = conn.execute(
            """SELECT u.id, u.channel, u.channel_user_id, u.role, wa.email,
                      ub.reason AS ban_reason, ub.banned_at
               FROM platform_users u
               LEFT JOIN web_accounts wa ON wa.user_id=u.id
               LEFT JOIN user_bans ub ON ub.user_id=u.id
               ORDER BY u.id DESC LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [dict(row) for row in rows]


def ban_platform_user(user_id, reason="", banned_by="admin"):
    reason = (reason or "").strip()[:500]
    with connect() as conn:
        exists = conn.execute("SELECT id FROM platform_users WHERE id=?", (int(user_id),)).fetchone()
        if not exists:
            raise ValueError("Пользователь с таким ID не найден.")
        conn.execute(
            """INSERT INTO user_bans(user_id, reason, banned_by)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 reason=excluded.reason, banned_at=CURRENT_TIMESTAMP, banned_by=excluded.banned_by""",
            (int(user_id), reason, str(banned_by)[:120]),
        )


def unban_platform_user(user_id):
    with connect() as conn:
        cur = conn.execute("DELETE FROM user_bans WHERE user_id=?", (int(user_id),))
        if cur.rowcount != 1:
            raise ValueError("Этот пользователь не заблокирован.")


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


def _password_digest(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 310000).hex()
    return salt + "$" + digest


def normalize_phone_number(value):
    """Normalize phone number to E.164; ownership verification is a separate step."""
    raw = "".join(ch for ch in str(value or "") if ch.isdigit() or ch == "+")
    if raw.startswith("8") and len(raw) == 11:
        raw = "+7" + raw[1:]
    elif raw.startswith("7") and len(raw) == 11:
        raw = "+" + raw
    elif raw.startswith("9") and len(raw) == 10:
        raw = "+7" + raw
    if not raw.startswith("+") or not raw[1:].isdigit() or not (8 <= len(raw[1:]) <= 15):
        raise ValueError("Введите телефон в международном формате, например +7 900 123-45-67.")
    return raw


def assess_registration_risk(role, email, company_name="", contact_name=""):
    """Explainable checks. Repeated names are deliberately ignored."""
    score, reasons = 0, []
    domain = (email or "").strip().lower().rsplit("@", 1)[-1]
    if domain in {"mailinator.com", "10minutemail.com", "tempmail.com", "guerrillamail.com"}:
        score += 45
        reasons.append("одноразовый почтовый домен")
    if role == "employer":
        normalized_company = "".join(ch for ch in (company_name or "").casefold() if ch.isalnum())
        if company_name.strip():
            with connect() as conn:
                duplicate = conn.execute("SELECT 1 FROM employer_profiles WHERE LOWER(company_name)=LOWER(?) LIMIT 1", (company_name.strip(),)).fetchone()
            if duplicate:
                score += 35
                reasons.append("название организации уже встречается на платформе — нужна проверка связи")
        if len(normalized_company) < 3:
            score += 20
            reasons.append("слишком короткое название организации")
        if not (contact_name or "").strip():
            score += 10
            reasons.append("не указано контактное лицо")
    level = "high" if score >= 60 else "review" if score >= 30 else "low"
    return score, level, "; ".join(reasons)


def list_registration_risk_cases(limit=50):
    with connect() as conn:
        rows = conn.execute("SELECT rc.id, rc.user_id, rc.risk_score, rc.risk_level, rc.reasons, rc.created_at, u.role, wa.email, p.phone_e164, ep.company_name FROM registration_risk_cases rc JOIN platform_users u ON u.id=rc.user_id LEFT JOIN web_accounts wa ON wa.user_id=u.id LEFT JOIN web_account_phones p ON p.user_id=u.id LEFT JOIN employer_profiles ep ON ep.user_id=u.id WHERE rc.status=? ORDER BY rc.risk_score DESC, rc.created_at ASC LIMIT ?", ("pending", max(1, min(int(limit), 100)))).fetchall()
    return [dict(row) for row in rows]


def resolve_registration_risk_case(case_id, reviewed_by="admin"):
    with connect() as conn:
        cur = conn.execute("UPDATE registration_risk_cases SET status=?, reviewed_at=CURRENT_TIMESTAMP, reviewed_by=? WHERE id=? AND status=?", ("reviewed", str(reviewed_by)[:120], int(case_id), "pending"))
        if cur.rowcount != 1:
            raise ValueError("Заявка не найдена или уже обработана.")

def create_web_account(email, password, role, display_name="", city="", company_name="", contact_name="", desired_position="", phone="", desired_positions=None, open_to_any=False):
    email = (email or "").strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
        raise ValueError("Введите корректный адрес электронной почты.")
    if len(password or "") < 10 or len(password or "") > 128:
        raise ValueError("Пароль должен содержать от 10 до 128 символов.")
    if role not in {"candidate", "employer"}:
        raise ValueError("Выберите тип аккаунта.")
    # Public registration requires a phone in main.py; internal callers may omit it.
    phone = normalize_phone_number(phone) if (phone or "").strip() else ""
    desired_position = (desired_position or "").strip()
    if role == "candidate" and desired_position and not is_valid_candidate_profession(desired_position):
        raise ValueError("Выберите профессию из предложенного списка.")
    user = get_or_create_user("web", email, role)
    with connect() as conn:
        exists = conn.execute("SELECT user_id FROM web_accounts WHERE user_id=?", (user["id"],)).fetchone()
        if exists:
            raise ValueError("Аккаунт с таким адресом уже существует. Войдите.")
        if role == "candidate":
            conn.execute(
                """INSERT INTO candidate_profiles(user_id, display_name, city, visibility)
                   VALUES (?, ?, ?, 'private')
                   ON CONFLICT(user_id) DO NOTHING""",
                (user["id"], (display_name or "")[:120], (city or "")[:120]),
            )
            positions = []
            for title in [desired_position] + list(desired_positions or []):
                title = (title or "").strip()[:180]
                if title and title not in positions:
                    if not is_valid_candidate_profession(title):
                        raise ValueError("Выберите все профессии из предложенного списка.")
                    positions.append(title)
            desired_position = positions[0] if positions else ""
            conn.execute(
                """INSERT INTO candidate_resume_details(user_id, desired_position, profession_area, updated_at)
                   VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(user_id) DO UPDATE SET desired_position=excluded.desired_position,
                     profession_area=excluded.profession_area, updated_at=CURRENT_TIMESTAMP""",
                (user["id"], desired_position, candidate_profession_area(desired_position)),
            )
            for order, title in enumerate(positions):
                conn.execute("INSERT OR IGNORE INTO candidate_desired_positions(user_id, position, sort_order) VALUES (?, ?, ?)", (user["id"], title, order))
            conn.execute("INSERT INTO candidate_work_preferences(user_id, open_to_any) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET open_to_any=excluded.open_to_any", (user["id"], 1 if open_to_any else 0))
        else:
            if not (company_name or "").strip():
                raise ValueError("Укажите название компании.")
            conn.execute(
                """INSERT INTO employer_profiles(user_id, company_name, contact_name, verification_status)
                   VALUES (?, ?, ?, 'pending')
                   ON CONFLICT(user_id) DO NOTHING""",
                (user["id"], company_name.strip()[:180], (contact_name or "").strip()[:120]),
            )
        conn.execute(
            "INSERT INTO web_accounts(user_id, email, password_hash) VALUES (?, ?, ?)",
            (user["id"], email, _password_digest(password)),
        )
        if phone:
            try:
                conn.execute("INSERT INTO web_account_phones(user_id, phone_e164, verified) VALUES (?, ?, 0)", (user["id"], phone))
            except Exception as exc:
                if "unique" in str(exc).lower() or "duplicate" in str(exc).lower():
                    raise ValueError("Этот номер уже используется другим аккаунтом.") from exc
                raise
        risk_score, risk_level, reasons = assess_registration_risk(role, email, company_name, contact_name)
        if risk_level != "low":
            conn.execute("INSERT INTO registration_risk_cases(user_id, risk_score, risk_level, reasons) VALUES (?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET risk_score=excluded.risk_score, risk_level=excluded.risk_level, reasons=excluded.reasons, status='pending', created_at=CURRENT_TIMESTAMP", (user["id"], risk_score, risk_level, reasons))
    return web_account(user["id"])


def authenticate_web_account(email, password):
    email = (email or "").strip().lower()
    now = datetime.now(timezone.utc)
    now_text = now.isoformat()
    with connect() as conn:
        attempt = conn.execute(
            "SELECT failed_attempts, locked_until FROM web_auth_attempts WHERE email=?",
            (email,),
        ).fetchone()
        if attempt and attempt["locked_until"] and attempt["locked_until"] > now_text:
            return None
        row = conn.execute(
            """SELECT wa.user_id, wa.password_hash, u.role
               FROM web_accounts wa JOIN platform_users u ON u.id=wa.user_id
               WHERE wa.email=?""",
            (email,),
        ).fetchone()
        valid = False
        if row:
            try:
                salt, expected = row["password_hash"].split("$", 1)
                actual = _password_digest(password or "", salt).split("$", 1)[1]
                valid = hmac.compare_digest(expected, actual)
            except (ValueError, TypeError):
                valid = False
        else:
            _password_digest(password or "")
        if valid:
            banned = conn.execute("SELECT user_id FROM user_bans WHERE user_id=?", (row["user_id"],)).fetchone()
            if banned:
                return None
            conn.execute("DELETE FROM web_auth_attempts WHERE email=?", (email,))
            return {"user_id": row["user_id"], "role": row["role"]}
        failed = (attempt["failed_attempts"] if attempt else 0) + 1
        locked_until = (now + timedelta(minutes=15)).isoformat() if failed >= 5 else None
        conn.execute(
            """INSERT INTO web_auth_attempts(email, failed_attempts, locked_until, updated_at)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(email) DO UPDATE SET
                 failed_attempts=excluded.failed_attempts,
                 locked_until=excluded.locked_until,
                 updated_at=CURRENT_TIMESTAMP""",
            (email, failed, locked_until),
        )
    return None


def web_account(user_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT u.id AS user_id, u.role, wa.email
               FROM platform_users u JOIN web_accounts wa ON wa.user_id=u.id
               WHERE u.id=?""",
            (int(user_id),),
        ).fetchone()
    return dict(row) if row else None


def update_web_candidate_profile(user_id, display_name, city, salary_min, skills, experience, visibility, employment_type="", desired_position="", profession_area="", specialization="", desired_positions=None, open_to_any=False):
    if visibility not in {"private", "employers"}:
        raise ValueError("Некорректная настройка видимости.")
    if salary_min is not None and (int(salary_min) < 0 or int(salary_min) > 100000000):
        raise ValueError("Проверьте желаемую зарплату.")
    desired_position = (desired_position or "").strip()[:180]
    if desired_position and not is_valid_candidate_profession(desired_position):
        with connect() as conn:
            existing = conn.execute(
                "SELECT desired_position FROM candidate_resume_details WHERE user_id=?",
                (int(user_id),),
            ).fetchone()
        if not existing or existing["desired_position"] != desired_position:
            raise ValueError("Выберите профессию из предложенного списка.")
    positions = []
    for title in [desired_position] + list(desired_positions or []):
        title = (title or "").strip()[:180]
        if title and title not in positions:
            if not is_valid_candidate_profession(title):
                raise ValueError("Выберите все профессии из предложенного списка.")
            positions.append(title)
    desired_position = positions[0] if positions else ""
    profession_area = (profession_area or "").strip() or candidate_profession_area(desired_position)
    specialization = (specialization or "").strip()[:250]
    if profession_area and profession_area not in CANDIDATE_PROFESSION_AREAS:
        raise ValueError("Выберите профессиональную область из списка.")
    with connect() as conn:
        row = conn.execute(
            "SELECT role FROM platform_users WHERE id=? AND channel='web'",
            (int(user_id),),
        ).fetchone()
        if not row or row["role"] != "candidate":
            raise ValueError("Профиль не найден.")
        conn.execute(
            """UPDATE candidate_profiles
               SET display_name=?, city=?, desired_salary_min=?, skills_text=?,
                   experience_text=?, visibility=?, employment_type=?, updated_at=CURRENT_TIMESTAMP
               WHERE user_id=?""",
            ((display_name or "").strip()[:120], (city or "").strip()[:120],
             salary_min, (skills or "").strip()[:2000], (experience or "").strip()[:4000],
             visibility, (employment_type or "").strip()[:120], int(user_id)),
        )
        conn.execute(
            """INSERT INTO candidate_resume_details
               (user_id, desired_position, profession_area, specialization, updated_at)
               VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 desired_position=excluded.desired_position,
                 profession_area=excluded.profession_area,
                 specialization=excluded.specialization,
                 updated_at=CURRENT_TIMESTAMP""",
            (int(user_id), desired_position, profession_area, specialization),
        )
        conn.execute("DELETE FROM candidate_desired_positions WHERE user_id=?", (int(user_id),))
        for order, title in enumerate(positions):
            conn.execute("INSERT INTO candidate_desired_positions(user_id, position, sort_order) VALUES (?, ?, ?)", (int(user_id), title, order))
        conn.execute("INSERT INTO candidate_work_preferences(user_id, open_to_any) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET open_to_any=excluded.open_to_any", (int(user_id), 1 if open_to_any else 0))


def save_candidate_photo(user_id, mime_type, encoded_data):
    if mime_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise ValueError("Поддерживаются только JPG, PNG и WebP.")
    encoded_data = (encoded_data or "").strip()
    if not encoded_data or len(encoded_data) > 2800000:
        raise ValueError("Фотография должна быть не больше 2 МБ.")
    with connect() as conn:
        row = conn.execute(
            "SELECT role FROM platform_users WHERE id=? AND channel='web'",
            (int(user_id),),
        ).fetchone()
        if not row or row["role"] != "candidate":
            raise ValueError("Профиль соискателя не найден.")
        conn.execute(
            """INSERT INTO candidate_resume_details
               (user_id, photo_mime, photo_data, updated_at)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 photo_mime=excluded.photo_mime, photo_data=excluded.photo_data,
                 updated_at=CURRENT_TIMESTAMP""",
            (int(user_id), mime_type, encoded_data),
        )


def delete_candidate_photo(user_id):
    with connect() as conn:
        conn.execute(
            """UPDATE candidate_resume_details
               SET photo_mime='', photo_data='', updated_at=CURRENT_TIMESTAMP
               WHERE user_id=?""",
            (int(user_id),),
        )


def get_candidate_photo(candidate_user_id, viewer_user_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT cp.visibility, d.photo_mime, d.photo_data
               FROM candidate_profiles cp
               JOIN platform_users candidate ON candidate.id=cp.user_id
               JOIN candidate_resume_details d ON d.user_id=cp.user_id
               WHERE cp.user_id=? AND candidate.channel='web' AND candidate.role='candidate'""",
            (int(candidate_user_id),),
        ).fetchone()
        if not row or not row["photo_data"] or not row["photo_mime"]:
            return None
        if int(candidate_user_id) != int(viewer_user_id):
            employer = conn.execute(
                """SELECT 1 FROM employer_profiles e
                   JOIN platform_users u ON u.id=e.user_id
                   WHERE e.user_id=? AND u.channel='web' AND u.role='employer'
                     AND e.verification_status='verified'""",
                (int(viewer_user_id),),
            ).fetchone()
            if not employer:
                return None
            if row["visibility"] != "employers":
                application_access = conn.execute(
                    """SELECT 1 FROM applications a
                       JOIN vacancies v ON v.id=a.vacancy_id
                       JOIN employer_profiles e ON e.id=v.employer_id
                       WHERE a.candidate_user_id=? AND e.user_id=? LIMIT 1""",
                    (int(candidate_user_id), int(viewer_user_id)),
                ).fetchone()
                if not application_access:
                    return None
        return {"mime_type": row["photo_mime"], "encoded_data": row["photo_data"]}


def _create_notification(conn, user_id, notification_type, title, body="", target_url="/account"):
    if not user_id:
        return
    conn.execute(
        """INSERT INTO user_notifications(user_id, notification_type, title, body, target_url)
           VALUES (?, ?, ?, ?, ?)""",
        (int(user_id), notification_type[:40], title[:180], body[:500], target_url[:300]),
    )


def get_user_notifications(user_id, mark_read=False, limit=50):
    limit = max(1, min(int(limit), 100))
    with connect() as conn:
        rows = conn.execute(
            """SELECT id, notification_type, title, body, target_url, read_at, created_at
               FROM user_notifications WHERE user_id=?
               ORDER BY created_at DESC, id DESC LIMIT ?""",
            (int(user_id), limit),
        ).fetchall()
        unread = conn.execute(
            "SELECT COUNT(*) AS count FROM user_notifications WHERE user_id=? AND read_at IS NULL",
            (int(user_id),),
        ).fetchone()["count"]
        if mark_read:
            conn.execute(
                "UPDATE user_notifications SET read_at=CURRENT_TIMESTAMP WHERE user_id=? AND read_at IS NULL",
                (int(user_id),),
            )
    return {"items": [dict(row) for row in rows], "unread_count": int(unread)}


def save_search(user_id, query="", city="", salary_from=None):
    query = (query or "").strip()[:120]
    city = (city or "").strip()[:100]
    if salary_from not in (None, ""):
        try:
            salary_from = max(0, min(int(salary_from), 100000000))
        except (TypeError, ValueError):
            raise ValueError("Укажите корректную минимальную зарплату.")
    else:
        salary_from = None
    if not query and not city and salary_from is None:
        raise ValueError("Добавьте должность, город или минимальную зарплату.")
    with connect() as conn:
        if not conn.execute(
            "SELECT 1 FROM candidate_profiles WHERE user_id=?", (int(user_id),)
        ).fetchone():
            raise ValueError("Сохранённые поиски доступны в кабинете соискателя.")
        existing = conn.execute(
            """SELECT id FROM saved_searches WHERE user_id=? AND query_text=? AND city=?
               AND COALESCE(salary_from, -1)=COALESCE(?, -1)""",
            (int(user_id), query, city, salary_from),
        ).fetchone()
        if existing:
            return existing["id"]
        cur = conn.execute(
            """INSERT INTO saved_searches(user_id, query_text, city, salary_from)
               VALUES (?, ?, ?, ?) RETURNING id""",
            (int(user_id), query, city, salary_from),
        )
        return cur.fetchone()["id"]


def list_saved_searches(user_id):
    with connect() as conn:
        rows = conn.execute(
            """SELECT id, query_text, city, salary_from, created_at
               FROM saved_searches WHERE user_id=? ORDER BY created_at DESC, id DESC""",
            (int(user_id),),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_saved_search(user_id, search_id):
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM saved_searches WHERE id=? AND user_id=?",
            (int(search_id), int(user_id)),
        )
        if cur.rowcount != 1:
            raise ValueError("Сохранённый поиск не найден.")


def _notify_saved_searches(conn, vacancy_id):
    vacancy = conn.execute(
        """SELECT id, title, description, city, salary_max
           FROM vacancies WHERE id=? AND status='active'""",
        (int(vacancy_id),),
    ).fetchone()
    if not vacancy:
        return
    searches = conn.execute(
        "SELECT id, user_id, query_text, city, salary_from FROM saved_searches"
    ).fetchall()
    haystack = f"{vacancy['title']} {vacancy['description']}".casefold()
    vacancy_city = (vacancy["city"] or "").casefold()
    for search in searches:
        if search["query_text"] and search["query_text"].casefold() not in haystack:
            continue
        if search["city"] and search["city"].casefold() not in vacancy_city:
            continue
        if search["salary_from"] is not None and (
            vacancy["salary_max"] is None or int(vacancy["salary_max"]) < int(search["salary_from"])
        ):
            continue
        _create_notification(
            conn, search["user_id"], "saved_search",
            "Новая вакансия по вашему поиску",
            f"«{vacancy['title']}» — {vacancy['city']}.",
            f"/vacancy/{vacancy['id']}"
        )


def apply_web_user(user_id, vacancy_id, message=""):
    with connect() as conn:
        candidate = conn.execute(
            "SELECT 1 FROM candidate_profiles WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        if not candidate:
            raise ValueError("Сначала заполните анкету.")
        vacancy = conn.execute(
            """SELECT v.status, v.title, e.user_id AS employer_user_id
               FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.id=?""",
            (int(vacancy_id),),
        ).fetchone()
        if not vacancy or vacancy["status"] != "active":
            raise ValueError("Эта вакансия уже недоступна.")
        try:
            cur = conn.execute(
                """INSERT INTO applications(vacancy_id, candidate_user_id, message)
                   VALUES (?, ?, ?) RETURNING id""",
                (int(vacancy_id), int(user_id), (message or "").strip()[:1000]),
            )
        except (sqlite3.IntegrityError, psycopg2.IntegrityError):
            raise ValueError("Вы уже откликались на эту вакансию.")
        application_id = cur.fetchone()["id"]
        _create_notification(
            conn, vacancy["employer_user_id"], "application",
            "Новый отклик", f"На вакансию «{vacancy['title']}» поступил отклик.",
            f"/application/{application_id}/messages"
        )
        return application_id


def toggle_saved_vacancy(user_id, vacancy_id):
    with connect() as conn:
        if not conn.execute(
            "SELECT 1 FROM candidate_profiles WHERE user_id=?", (int(user_id),)
        ).fetchone():
            raise ValueError("Избранное доступно в кабинете соискателя.")
        if not conn.execute(
            "SELECT 1 FROM vacancies WHERE id=? AND status='active'", (int(vacancy_id),)
        ).fetchone():
            raise ValueError("Вакансия уже недоступна.")
        saved = conn.execute(
            "SELECT 1 FROM saved_vacancies WHERE user_id=? AND vacancy_id=?",
            (int(user_id), int(vacancy_id)),
        ).fetchone()
        if saved:
            conn.execute(
                "DELETE FROM saved_vacancies WHERE user_id=? AND vacancy_id=?",
                (int(user_id), int(vacancy_id)),
            )
            return False
        conn.execute(
            "INSERT INTO saved_vacancies(user_id, vacancy_id) VALUES (?, ?)",
            (int(user_id), int(vacancy_id)),
        )
        return True


def _application_participants(conn, user_id, application_id):
    row = conn.execute(
        """SELECT a.id, a.candidate_user_id, e.user_id AS employer_user_id,
                  v.title, v.city, cp.display_name, e.company_name
           FROM applications a
           JOIN vacancies v ON v.id=a.vacancy_id
           JOIN employer_profiles e ON e.id=v.employer_id
           JOIN candidate_profiles cp ON cp.user_id=a.candidate_user_id
           WHERE a.id=?""",
        (int(application_id),),
    ).fetchone()
    if not row or int(user_id) not in (int(row["candidate_user_id"]), int(row["employer_user_id"])):
        raise ValueError("Переписка недоступна.")
    return row


def send_application_message(user_id, application_id, body):
    body = (body or "").strip()
    if not body:
        raise ValueError("Напишите сообщение.")
    if len(body) > 2000:
        raise ValueError("Сообщение не должно превышать 2000 символов.")
    with connect() as conn:
        application = _application_participants(conn, user_id, application_id)
        cur = conn.execute(
            """INSERT INTO application_messages(application_id, sender_user_id, body)
               VALUES (?, ?, ?) RETURNING id""",
            (int(application_id), int(user_id), body),
        )
        message_id = cur.fetchone()["id"]
        recipient_id = (
            application["employer_user_id"]
            if int(user_id) == int(application["candidate_user_id"])
            else application["candidate_user_id"]
        )
        _create_notification(
            conn, recipient_id, "message", "Новое сообщение",
            f"Новое сообщение по вакансии «{application['title']}».",
            f"/application/{application_id}/messages"
        )
        return message_id


def get_application_messages(user_id, application_id):
    with connect() as conn:
        application = _application_participants(conn, user_id, application_id)
        conn.execute(
            """UPDATE application_messages SET read_at=CURRENT_TIMESTAMP
               WHERE application_id=? AND sender_user_id<>? AND read_at IS NULL""",
            (int(application_id), int(user_id)),
        )
        rows = conn.execute(
            """SELECT m.id, m.sender_user_id, m.body, m.created_at, m.read_at,
                      CASE WHEN m.sender_user_id=? THEN 'Вы'
                           WHEN m.sender_user_id=a.candidate_user_id THEN COALESCE(cp.display_name, 'Соискатель')
                           ELSE COALESCE(e.company_name, 'Работодатель') END AS sender_label
               FROM application_messages m
               JOIN applications a ON a.id=m.application_id
               JOIN vacancies v ON v.id=a.vacancy_id
               JOIN employer_profiles e ON e.id=v.employer_id
               JOIN candidate_profiles cp ON cp.user_id=a.candidate_user_id
               WHERE m.application_id=? ORDER BY m.created_at ASC, m.id ASC LIMIT 200""",
            (int(user_id), int(application_id)),
        ).fetchall()
    return {
        "application_id": int(application_id),
        "title": application["title"],
        "city": application["city"],
        "candidate_name": application["display_name"],
        "company_name": application["company_name"],
        "messages": [dict(row) for row in rows],
    }


def withdraw_web_application(user_id, application_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT a.status FROM applications a
               JOIN platform_users u ON u.id=a.candidate_user_id
               WHERE a.id=? AND a.candidate_user_id=? AND u.channel='web'""",
            (int(application_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Отклик не найден.")
        if row["status"] in {"rejected", "hired", "withdrawn"}:
            raise ValueError("Этот отклик уже завершён.")
        conn.execute(
            "UPDATE applications SET status='withdrawn' WHERE id=? AND candidate_user_id=?",
            (int(application_id), int(user_id)),
        )


def web_candidate_dashboard(user_id):
    with connect() as conn:
        profile = conn.execute(
            """SELECT cp.display_name, cp.city, cp.desired_salary_min, cp.employment_type,
                      cp.skills_text, cp.experience_text, cp.visibility, cp.updated_at,
                      COALESCE(d.desired_position, '') AS desired_position,
                      COALESCE(d.profession_area, '') AS profession_area,
                      COALESCE(d.specialization, '') AS specialization,
                      COALESCE(wp.open_to_any, 0) AS open_to_any,
                      CASE WHEN COALESCE(d.photo_data, '')<>'' THEN 1 ELSE 0 END AS has_photo
               FROM candidate_profiles cp
               LEFT JOIN candidate_resume_details d ON d.user_id=cp.user_id
               LEFT JOIN candidate_work_preferences wp ON wp.user_id=cp.user_id
               WHERE cp.user_id=?""",
            (int(user_id),),
        ).fetchone()
        desired_positions = conn.execute("SELECT position FROM candidate_desired_positions WHERE user_id=? ORDER BY sort_order, position", (int(user_id),)).fetchall()
        applications = conn.execute(
            """SELECT a.id, a.status, a.created_at, v.title, v.city, v.id AS vacancy_id
               FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
               WHERE a.candidate_user_id=? ORDER BY a.created_at DESC LIMIT 50""",
            (int(user_id),),
        ).fetchall()
        saved = conn.execute(
            """SELECT v.id, v.title, v.city, v.salary_min, v.salary_max, v.created_at
               FROM saved_vacancies s JOIN vacancies v ON v.id=s.vacancy_id
               WHERE s.user_id=? AND v.status='active'
               ORDER BY s.created_at DESC LIMIT 50""",
            (int(user_id),),
        ).fetchall()
        invitations = conn.execute(
            """SELECT i.id, i.note, i.status, i.created_at, v.title, v.city,
                      e.company_name, v.id AS vacancy_id
               FROM candidate_invitations i
               JOIN vacancies v ON v.id=i.vacancy_id
               JOIN employer_profiles e ON e.user_id=i.employer_user_id
               WHERE i.candidate_user_id=?
               ORDER BY i.created_at DESC LIMIT 30""",
            (int(user_id),),
        ).fetchall()
    profile_data = dict(profile) if profile else None
    if profile_data:
        profile_data["desired_positions"] = [row["position"] for row in desired_positions]
    return {"profile": profile_data,
            "applications": [dict(row) for row in applications],
            "saved": [dict(row) for row in saved],
            "invitations": [dict(row) for row in invitations]}



# Military-recruitment terms are not accepted as ordinary job listings.
# Such submissions are held out of automated publication and paid promotion.
MILITARY_RECRUITMENT_TERMS = (
    "сво", "пво", "военная служба", "служба по контракту",
    "контрактная служба", "военнослужащ", "вооруженные силы",
    "вооружённые силы", "министерство обороны", "минобороны",
    "военкомат", "пункт отбора", "добровольческий батальон",
    "доброволец", "штурмовик", "боевые действия", "зона боевых",
    "участник сво", "контрактник", "военный контракт",
)


def is_restricted_military_recruitment(title, description):
    text = " ".join((title or "", description or "")).casefold()
    normalized = re.sub(r"ё", "е", text)
    for term in MILITARY_RECRUITMENT_TERMS:
        needle = term.casefold().replace("ё", "е")
        if " " in needle:
            if needle in normalized:
                return True
        elif re.search(r"(?<![а-яa-z0-9])" + re.escape(needle) + r"(?![а-яa-z0-9])", normalized):
            return True
    return False

def create_web_vacancy(user_id, title, city, description, salary_min=None, salary_max=None, schedule="", employment_type=""):
    with connect() as conn:
        employer = conn.execute(
            """SELECT e.id, e.verification_status FROM employer_profiles e
               JOIN platform_users u ON u.id=e.user_id
               WHERE e.user_id=? AND u.channel='web'""",
            (int(user_id),),
        ).fetchone()
        if not employer:
            raise ValueError("Профиль работодателя не найден.")
        if employer["verification_status"] != "verified":
            raise ValueError("Публикация станет доступна после проверки компании. Черновик можно подготовить, но разместить его пока нельзя.")
        if not (title or "").strip() or not (city or "").strip() or not (description or "").strip():
            raise ValueError("Заполните должность, город и описание.")
        if is_restricted_military_recruitment(title, description):
            raise ValueError("Объявления о военной службе, СВО, ПВО, контрактном наборе и боевых должностях не принимаются в автоматическую публикацию или платное продвижение.")
        if salary_min is not None and salary_max is not None and int(salary_max) < int(salary_min):
            raise ValueError("Максимальная зарплата не может быть меньше минимальной.")
        cur = conn.execute(
            """INSERT INTO vacancies(employer_id, title, city, description, salary_min,
                       salary_max, schedule, employment_type, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending') RETURNING id""",
            (employer["id"], title.strip()[:180], city.strip()[:120],
             description.strip()[:4000], salary_min, salary_max,
             (schedule or "").strip()[:120], (employment_type or "").strip()[:80]),
        )
        vacancy_id = cur.fetchone()["id"]
        conn.execute(
            "INSERT INTO vacancy_freshness(vacancy_id, confirmed_at) VALUES (?, CURRENT_TIMESTAMP)",
            (vacancy_id,),
        )
        return vacancy_id


def web_employer_dashboard(user_id, application_status="", vacancy_id=None):
    if application_status and application_status not in {"new", "viewed", "interview", "rejected", "hired"}:
        raise ValueError("Некорректный фильтр статуса.")
    with connect() as conn:
        employer = conn.execute(
            """SELECT id, company_name, contact_name, verification_status
               FROM employer_profiles WHERE user_id=?""",
            (int(user_id),),
        ).fetchone()
        if not employer:
            return {"employer": None, "vacancies": [], "applications": []}
        vacancies = conn.execute(
            """SELECT v.id, v.title, v.city, v.status, v.salary_min, v.salary_max,
                      COALESCE(f.confirmed_at, v.created_at) AS confirmed_at,
                      COUNT(a.id) AS application_count
               FROM vacancies v LEFT JOIN applications a ON a.vacancy_id=v.id
               LEFT JOIN vacancy_freshness f ON f.vacancy_id=v.id
               WHERE v.employer_id=? GROUP BY v.id, f.confirmed_at
               ORDER BY v.created_at DESC LIMIT 50""",
            (employer["id"],),
        ).fetchall()
        application_clauses = ["v.employer_id=?"]
        application_params = [employer["id"]]
        if application_status:
            application_clauses.append("a.status=?")
            application_params.append(application_status)
        if vacancy_id is not None:
            application_clauses.append("v.id=?")
            application_params.append(int(vacancy_id))
        applications = conn.execute(
            """SELECT a.id, a.status, a.message, a.created_at, v.title, v.id AS vacancy_id,
                      a.candidate_user_id, c.display_name, c.city, c.skills_text, c.experience_text,
                      COALESCE(d.desired_position, '') AS desired_position,
                      CASE WHEN COALESCE(d.photo_data, '')<>'' THEN 1 ELSE 0 END AS has_photo
               FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
               JOIN candidate_profiles c ON c.user_id=a.candidate_user_id
               LEFT JOIN candidate_resume_details d ON d.user_id=c.user_id
               WHERE """ + " AND ".join(application_clauses) +
               " ORDER BY a.created_at DESC LIMIT 100",
            tuple(application_params),
        ).fetchall()
    return {"employer": dict(employer), "vacancies": [dict(row) for row in vacancies],
            "applications": [dict(row) for row in applications]}


def web_update_vacancy_status(user_id, vacancy_id, action):
    if action not in {"pause", "close", "reopen"}:
        raise ValueError("Недопустимое действие с вакансией.")
    with connect() as conn:
        row = conn.execute(
            """SELECT v.status, e.verification_status
               FROM vacancies v JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.id=? AND e.user_id=?""",
            (int(vacancy_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Вакансия не найдена в вашем кабинете.")
        if row["verification_status"] != "verified":
            raise ValueError("Управление публикацией доступно после проверки компании.")
        current = row["status"]
        if action == "pause":
            if current != "active":
                raise ValueError("Приостановить можно только опубликованную вакансию.")
            new_status = "paused"
        elif action == "close":
            if current not in {"active", "paused"}:
                raise ValueError("Закрыть можно опубликованную или приостановленную вакансию.")
            new_status = "closed"
        else:
            if current not in {"paused", "closed"}:
                raise ValueError("Повторно отправить можно приостановленную или закрытую вакансию.")
            new_status = "pending"
        conn.execute(
            "UPDATE vacancies SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_status, int(vacancy_id)),
        )
    return new_status


def web_update_application_status(user_id, application_id, status):
    if status not in {"viewed", "interview", "rejected", "hired"}:
        raise ValueError("Недопустимый статус.")
    with connect() as conn:
        row = conn.execute(
            """SELECT a.id, a.candidate_user_id, v.title
               FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
               JOIN employer_profiles e ON e.id=v.employer_id
               WHERE a.id=? AND e.user_id=?""",
            (int(application_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Отклик не найден.")
        conn.execute("UPDATE applications SET status=? WHERE id=?", (status, int(application_id)))
        labels = {
            "viewed": "Работодатель просмотрел отклик",
            "interview": "Вас пригласили на собеседование",
            "rejected": "Работодатель отказал",
            "hired": "Вас приняли на работу",
        }
        _create_notification(
            conn, row["candidate_user_id"], "application_status", labels[status],
            f"Статус отклика на вакансию «{row['title']}» изменён.",
            f"/candidate"
        )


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
    if is_restricted_military_recruitment(title, description):
        raise ValueError("Объявления о военной службе, СВО, ПВО, контрактном наборе и боевых должностях не принимаются к публикации.")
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
    if decision == "active":
        with connect() as conn:
            candidate = conn.execute(
                "SELECT title, description FROM vacancies WHERE id=?",
                (int(vacancy_id),),
            ).fetchone()
        if candidate and is_restricted_military_recruitment(candidate["title"], candidate["description"]):
            raise ValueError("Эта вакансия содержит признаки военного набора и не может быть опубликована.")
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
        if decision == "active":
            _notify_saved_searches(conn, vacancy_id)


def verify_employer(admin_channel_user_id, employer_id):
    admin = get_or_create_user("telegram", admin_channel_user_id, "admin")
    with connect() as conn:
        conn.execute("UPDATE platform_users SET role='admin' WHERE id=?", (admin["id"],))
        row = conn.execute(
            """SELECT u.channel_user_id, u.channel
               FROM employer_profiles e JOIN platform_users u ON u.id=e.user_id
               WHERE e.id=?""",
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
        return str(row["channel_user_id"]) if row["channel"] == "telegram" else None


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
            """SELECT u.channel_user_id, u.channel
               FROM employer_profiles e JOIN platform_users u ON u.id=e.user_id
               WHERE e.id=? AND e.verification_status='pending'""",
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
        return str(row["channel_user_id"]) if row["channel"] == "telegram" else None


def confirm_vacancy_freshness(user_id, vacancy_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT v.id FROM vacancies v
               JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.id=? AND e.user_id=? AND e.verification_status='verified'
                 AND v.status='active'""",
            (int(vacancy_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Можно подтвердить только свою опубликованную вакансию.")
        conn.execute(
            """INSERT INTO vacancy_freshness(vacancy_id, confirmed_at)
               VALUES (?, CURRENT_TIMESTAMP)
               ON CONFLICT(vacancy_id) DO UPDATE SET confirmed_at=CURRENT_TIMESTAMP""",
            (int(vacancy_id),),
        )


def report_vacancy(user_id, vacancy_id, reason, details=""):
    allowed = {"fraud", "closed", "wrong_salary", "duplicate", "other"}
    if reason not in allowed:
        raise ValueError("Выберите причину жалобы.")
    details = (details or "").strip()
    if len(details) > 1000:
        raise ValueError("Комментарий слишком длинный.")
    with connect() as conn:
        vacancy = conn.execute(
            "SELECT id FROM vacancies WHERE id=? AND status='active'",
            (int(vacancy_id),),
        ).fetchone()
        if not vacancy:
            raise ValueError("Вакансия больше недоступна.")
        try:
            cur = conn.execute(
                """INSERT INTO vacancy_reports(vacancy_id, reporter_user_id, reason, details)
                   VALUES (?, ?, ?, ?) RETURNING id""",
                (int(vacancy_id), int(user_id), reason, details),
            )
        except Exception as exc:
            if "UNIQUE" in str(exc).upper():
                raise ValueError("Вы уже отправляли жалобу на эту вакансию.") from exc
            raise
        return cur.fetchone()["id"]


def list_vacancy_reports():
    with connect() as conn:
        rows = conn.execute(
            """SELECT r.id, r.vacancy_id, r.reason, r.details, r.status, r.created_at,
                      v.title, v.city, u.channel, u.channel_user_id
               FROM vacancy_reports r JOIN vacancies v ON v.id=r.vacancy_id
               JOIN platform_users u ON u.id=r.reporter_user_id
               WHERE r.status='pending' ORDER BY r.created_at ASC LIMIT 100"""
        ).fetchall()
    return [dict(row) for row in rows]


def resolve_vacancy_report(admin_channel_user_id, report_id, decision):
    if decision not in {"reviewed", "dismissed", "removed"}:
        raise ValueError("Недопустимое решение по жалобе.")
    admin = get_or_create_user("telegram", admin_channel_user_id, "admin")
    with connect() as conn:
        conn.execute("UPDATE platform_users SET role='admin' WHERE id=?", (admin["id"],))
        row = conn.execute(
            "SELECT vacancy_id FROM vacancy_reports WHERE id=? AND status='pending'",
            (int(report_id),),
        ).fetchone()
        if not row:
            raise ValueError("Открытая жалоба не найдена.")
        conn.execute(
            "UPDATE vacancy_reports SET status=? WHERE id=?",
            (decision, int(report_id)),
        )
        if decision == "removed":
            conn.execute(
                "UPDATE vacancies SET status='rejected', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (row["vacancy_id"],),
            )
        conn.execute(
            """INSERT INTO moderation_events(actor_user_id, entity_type, entity_id, action)
               VALUES (?, 'vacancy_report', ?, ?)""",
            (admin["id"], int(report_id), decision),
        )



def create_employer_review(user_id, employer_id, review_type, job_title, employment_period,
                           rating, pros, cons, body, recommend=False):
    """Submit an anonymous, moderated review; reviewer identity remains private."""
    review_type = (review_type or "").strip()
    job_title = (job_title or "").strip()[:160]
    employment_period = (employment_period or "").strip()[:100]
    pros = (pros or "").strip()[:2000]
    cons = (cons or "").strip()[:2000]
    body = (body or "").strip()[:4000]
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        raise ValueError("Поставьте оценку от 1 до 5.")
    if review_type not in {"work", "interview"}:
        raise ValueError("Выберите тип отзыва.")
    if not 1 <= rating <= 5 or len(pros) < 15 or len(body) < 30:
        raise ValueError("Добавьте оценку, содержательные плюсы и подробный отзыв (не менее 30 символов).")
    if review_type == "work" and not employment_period:
        raise ValueError("Укажите период работы в компании.")
    with connect() as conn:
        candidate = conn.execute(
            """SELECT u.id FROM platform_users u
               JOIN web_accounts wa ON wa.user_id=u.id
               JOIN candidate_profiles cp ON cp.user_id=u.id
               WHERE u.id=? AND u.role='candidate' AND u.channel='web'""",
            (int(user_id),),
        ).fetchone()
        employer = conn.execute(
            "SELECT id, user_id FROM employer_profiles WHERE id=? AND verification_status='verified'",
            (int(employer_id),),
        ).fetchone()
        if not candidate:
            raise ValueError("Оставить отзыв может только зарегистрированный соискатель с заполненной анкетой.")
        if not employer:
            raise ValueError("Компания не найдена или ещё не прошла проверку.")
        if int(employer["user_id"]) == int(user_id):
            raise ValueError("Нельзя оставить отзыв о собственной компании.")
        if review_type == "interview":
            interaction = conn.execute(
                """SELECT 1 FROM applications a JOIN vacancies v ON v.id=a.vacancy_id
                   WHERE a.candidate_user_id=? AND v.employer_id=? LIMIT 1""",
                (int(user_id), int(employer_id)),
            ).fetchone()
            if not interaction:
                raise ValueError("Отзыв о собеседовании доступен после отклика на вакансию этой компании.")
        year = datetime.now(timezone.utc).year
        existing = conn.execute(
            """SELECT id FROM employer_reviews
               WHERE reviewer_user_id=? AND employer_id=? AND review_type=? AND review_year=?""",
            (int(user_id), int(employer_id), review_type, year),
        ).fetchone()
        if existing:
            raise ValueError("Вы уже оставляли такой отзыв об этой компании в текущем году.")
        try:
            cur = conn.execute(
                """INSERT INTO employer_reviews
                   (employer_id, reviewer_user_id, review_type, job_title, employment_period,
                    rating, pros, cons, body, recommend, review_year)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id""",
                (int(employer_id), int(user_id), review_type, job_title, employment_period,
                 rating, pros, cons, body, 1 if recommend else 0, year),
            )
        except (sqlite3.IntegrityError, psycopg2.IntegrityError):
            raise ValueError("Вы уже оставляли такой отзыв об этой компании в текущем году.")
        return cur.fetchone()["id"]


def get_public_employer_page(employer_id):
    with connect() as conn:
        employer = conn.execute(
            """SELECT id, company_name, verification_status, created_at
               FROM employer_profiles WHERE id=? AND verification_status='verified'""",
            (int(employer_id),),
        ).fetchone()
        if not employer:
            return None
        reviews = conn.execute(
            """SELECT id, review_type, job_title, employment_period, rating, pros, cons,
                      body, recommend, employer_response, created_at
               FROM employer_reviews WHERE employer_id=? AND status='approved'
               ORDER BY created_at DESC LIMIT 100""",
            (int(employer_id),),
        ).fetchall()
        vacancies = conn.execute(
            """SELECT id, title, city, salary_min, salary_max, created_at
               FROM vacancies WHERE employer_id=? AND status='active'
               ORDER BY created_at DESC LIMIT 30""",
            (int(employer_id),),
        ).fetchall()
        stats = conn.execute(
            """SELECT COUNT(*) AS review_count, AVG(rating) AS average_rating,
                      SUM(CASE WHEN recommend=1 THEN 1 ELSE 0 END) AS recommend_count
               FROM employer_reviews WHERE employer_id=? AND status='approved'""",
            (int(employer_id),),
        ).fetchone()
    return {
        "employer": dict(employer),
        "reviews": [dict(row) for row in reviews],
        "vacancies": [dict(row) for row in vacancies],
        "review_count": int(stats["review_count"] or 0),
        "average_rating": round(float(stats["average_rating"] or 0), 1),
        "recommend_count": int(stats["recommend_count"] or 0),
    }


def list_employer_reviews_for_owner(user_id):
    with connect() as conn:
        rows = conn.execute(
            """SELECT r.id, r.review_type, r.job_title, r.employment_period, r.rating,
                      r.pros, r.cons, r.body, r.recommend, r.status, r.employer_response,
                      r.created_at, e.company_name
               FROM employer_reviews r JOIN employer_profiles e ON e.id=r.employer_id
               WHERE e.user_id=? ORDER BY r.created_at DESC LIMIT 100""",
            (int(user_id),),
        ).fetchall()
    return [dict(row) for row in rows]


def respond_to_employer_review(user_id, review_id, response):
    response = (response or "").strip()[:1200]
    if len(response) < 10:
        raise ValueError("Ответ должен содержать не менее 10 символов.")
    with connect() as conn:
        row = conn.execute(
            """SELECT r.id FROM employer_reviews r
               JOIN employer_profiles e ON e.id=r.employer_id
               WHERE r.id=? AND e.user_id=? AND e.verification_status='verified'
                 AND r.status='approved'""",
            (int(review_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Опубликованный отзыв не найден в кабинете вашей компании.")
        conn.execute(
            """UPDATE employer_reviews SET employer_response=?, response_updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (response, int(review_id)),
        )


def list_pending_employer_reviews():
    with connect() as conn:
        rows = conn.execute(
            """SELECT r.id, r.review_type, r.job_title, r.employment_period, r.rating,
                      r.pros, r.cons, r.body, r.recommend, r.created_at,
                      e.company_name, u.id AS reviewer_user_id
               FROM employer_reviews r
               JOIN employer_profiles e ON e.id=r.employer_id
               JOIN platform_users u ON u.id=r.reviewer_user_id
               WHERE r.status='pending' ORDER BY r.created_at ASC LIMIT 100"""
        ).fetchall()
    return [dict(row) for row in rows]


def moderate_employer_review(admin_channel_user_id, review_id, decision):
    if decision not in {"approved", "rejected"}:
        raise ValueError("Решение должно быть approved или rejected.")
    admin = get_or_create_user("telegram", admin_channel_user_id, "admin")
    with connect() as conn:
        conn.execute("UPDATE platform_users SET role='admin' WHERE id=?", (admin["id"],))
        row = conn.execute(
            "SELECT id FROM employer_reviews WHERE id=? AND status='pending'",
            (int(review_id),),
        ).fetchone()
        if not row:
            raise ValueError("Отзыв не найден в очереди модерации.")
        conn.execute(
            "UPDATE employer_reviews SET status=? WHERE id=?",
            (decision, int(review_id)),
        )
        conn.execute(
            """INSERT INTO moderation_events(actor_user_id, entity_type, entity_id, action)
               VALUES (?, 'employer_review', ?, ?)""",
            (admin["id"], int(review_id), decision),
        )


def get_active_vacancy(vacancy_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT v.id, v.title, v.city, v.description, v.salary_min, v.salary_max,
                      v.schedule, v.employment_type, v.created_at,
                      COALESCE(f.confirmed_at, v.created_at) AS confirmed_at,
                      e.id AS employer_id, e.company_name, e.verification_status
               FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id
               LEFT JOIN vacancy_freshness f ON f.vacancy_id=v.id
               WHERE v.id=? AND v.status='active'""",
            (int(vacancy_id),),
        ).fetchone()
    return dict(row) if row else None


def list_sitemap_vacancies(limit=5000):
    """Return a broad batch of active vacancy URLs for the XML sitemap."""
    limit = max(1, min(int(limit), 5000))
    with connect() as conn:
        rows = conn.execute(
            """SELECT id
               FROM vacancies
               WHERE status='active'
               ORDER BY created_at DESC, id DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_active_vacancies(city="", limit=10, query="", salary_from=None):
    """Search only approved vacancies; all filters are optional and parameterized."""
    limit = max(1, min(int(limit), 50))
    conditions = ["status='active'"]
    params = []
    if city:
        conditions.append("LOWER(v.city) LIKE LOWER(?)")
        params.append(f"%{city[:100]}%")
    if query:
        conditions.append("(LOWER(v.title) LIKE LOWER(?) OR LOWER(v.description) LIKE LOWER(?) OR LOWER(v.schedule) LIKE LOWER(?) OR LOWER(v.employment_type) LIKE LOWER(?))")
        needle = f"%{query[:120]}%"
        params.extend([needle, needle, needle, needle])
    if salary_from is not None:
        conditions.append("(v.salary_max IS NOT NULL AND v.salary_max >= ?)")
        params.append(max(0, int(salary_from)))
    sql = (
        "SELECT v.id, v.title, v.city, v.salary_min, v.salary_max, v.description, v.schedule, v.employment_type, v.created_at, "
        "COALESCE(f.confirmed_at, v.created_at) AS confirmed_at, "
        "e.company_name, e.verification_status "
        "FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id "
        "LEFT JOIN vacancy_freshness f ON f.vacancy_id=v.id "
        "WHERE " + " AND ".join(conditions).replace("status='active'", "v.status='active'") +
        " ORDER BY v.created_at DESC LIMIT ?"
    )
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]


def list_city_active_vacancies(city, limit=50):
    """Fetch only active vacancies from one exact city for a city landing page."""
    limit = max(1, min(int(limit), 50))
    with connect() as conn:
        rows = conn.execute(
            """SELECT v.id, v.title, v.city, v.salary_min, v.salary_max, v.description, v.created_at,
                      COALESCE(f.confirmed_at, v.created_at) AS confirmed_at,
                      e.company_name, e.verification_status
               FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id
               LEFT JOIN vacancy_freshness f ON f.vacancy_id=v.id
               WHERE v.status='active' AND LOWER(TRIM(v.city))=LOWER(TRIM(?))
               ORDER BY v.created_at DESC LIMIT ?""",
            (str(city or "")[:100], limit),
        ).fetchall()
    return [dict(row) for row in rows]


SEO_PROFESSIONS = (
    {"slug":"voditel","name":"водителя","heading":"Работа водителем","label":"Водители","keywords":("водител", "водитель-экспедитор"),"intro":"Вакансии для водителей с разными категориями и форматами занятости. Сравнивайте требования, график, обязанности и указанную работодателем зарплату."},
    {"slug":"prodavets","name":"продавца","heading":"Работа продавцом","label":"Продавцы и кассиры","keywords":("продавец", "кассир"),"intro":"Предложения для продавцов и кассиров в торговле и обслуживании. Перед откликом уточните график, обязанности, оформление и систему оплаты."},
    {"slug":"kurier","name":"курьера","heading":"Работа курьером","label":"Курьеры","keywords":("курьер", "доставщик"),"intro":"Вакансии курьеров и сотрудников доставки. Сравнивайте территорию работы, формат доставки, график и условия вознаграждения."},
    {"slug":"menedzher","name":"менеджера","heading":"Работа менеджером","label":"Менеджеры","keywords":("менеджер",),"intro":"Подборка вакансий менеджеров разных направлений. Изучайте задачи, требования к опыту, формат работы и систему мотивации."},
    {"slug":"buhgalter","name":"бухгалтера","heading":"Работа бухгалтером","label":"Бухгалтеры","keywords":("бухгалтер",),"intro":"Вакансии для бухгалтеров и специалистов бухгалтерского учёта. Обращайте внимание на участок работы, используемые программы и требования к квалификации."},
    {"slug":"povar","name":"повара","heading":"Работа поваром","label":"Повара","keywords":("повар",),"intro":"Предложения для поваров и специалистов кухни. Сравнивайте меню и формат заведения, сменность, обязанности и условия работодателя."},
    {"slug":"gruzchik","name":"грузчика","heading":"Работа грузчиком","label":"Грузчики","keywords":("грузчик",),"intro":"Вакансии грузчиков и работников погрузочно-разгрузочных работ. Уточняйте физические требования, график, место работы и оплату."},
    {"slug":"uborshchik","name":"уборщика","heading":"Работа уборщиком","label":"Уборщики и клинеры","keywords":("уборщик", "уборщиц", "клинер"),"intro":"Вакансии в сфере уборки и клининга. Смотрите площадь и тип объекта, график, перечень задач и предоставление инвентаря."},
    {"slug":"okhrannik","name":"охранника","heading":"Работа охранником","label":"Охранники","keywords":("охранник", "охранница"),"intro":"Предложения в сфере охраны объектов. Проверяйте требования к документам и квалификации, режим смен и обязанности на посту."},
    {"slug":"operator","name":"оператора","heading":"Работа оператором","label":"Операторы","keywords":("оператор", "call-центр", "колл-центр"),"intro":"Вакансии операторов и специалистов контактных центров. Уточняйте входящие или исходящие задачи, обучение, график и систему оплаты."},
    {"slug":"elektrik","name":"электрика","heading":"Работа электриком","label":"Электрики","keywords":("электрик", "электромонтаж"),"intro":"Вакансии электриков и специалистов электромонтажа. Изучайте требования к допускам, опыту, объектам и условиям безопасности."},
    {"slug":"svarshchik","name":"сварщика","heading":"Работа сварщиком","label":"Сварщики","keywords":("сварщик", "сварка"),"intro":"Предложения для сварщиков. Перед откликом проверьте требуемые способы сварки, разряд, опыт, график и условия на объекте."},
    {"slug":"kladovshchik","name":"кладовщика","heading":"Работа кладовщиком","label":"Кладовщики и комплектовщики","keywords":("кладовщик", "комплектовщик"),"intro":"Вакансии складских специалистов. Сравнивайте обязанности, работу с учётными системами, график и условия материальной ответственности."},
    {"slug":"stroitel","name":"строителя","heading":"Работа в строительстве","label":"Строители и монтажники","keywords":("строитель", "монтажник", "отделочник", "штукатур", "плиточник"),"intro":"Вакансии строительных и монтажных специальностей. Уточняйте вид работ, объект, требования к инструменту, оплату и проживание, если оно предлагается."},
    {"slug":"raznorabochiy","name":"разнорабочего","heading":"Работа разнорабочим","label":"Разнорабочие","keywords":("разнорабоч", "подсобный рабоч"),"intro":"Предложения для разнорабочих и подсобных работников. Изучайте перечень задач, физическую нагрузку, график и порядок выплаты зарплаты."},
    {"slug":"administrator","name":"администратора","heading":"Работа администратором","label":"Администраторы","keywords":("администратор",),"intro":"Вакансии администраторов в компаниях и организациях. Смотрите круг обязанностей, требования к коммуникации, график и условия оформления."},
    {"slug":"dizayner","name":"дизайнера","heading":"Работа дизайнером","label":"Дизайнеры","keywords":("дизайнер",),"intro":"Предложения для дизайнеров. Обратите внимание на специализацию, требования к портфолио, программам и формат взаимодействия с командой."},
    {"slug":"razrabotchik","name":"разработчика","heading":"Работа разработчиком","label":"Разработчики","keywords":("разработчик", "программист"),"intro":"Вакансии разработчиков программного обеспечения. Сравнивайте стек технологий, уровень задач, требования к опыту и формат работы."}
)


def get_seo_profession(slug):
    return next((dict(item) for item in SEO_PROFESSIONS if item["slug"] == slug), None)


def _profession_conditions(profession):
    return " OR ".join("LOWER(v.title) LIKE LOWER(?)" for _ in profession["keywords"])


def list_profession_active_vacancies(slug, limit=50):
    profession = get_seo_profession(slug)
    if not profession:
        return []
    limit = max(1, min(int(limit), 50))
    params = tuple("%" + word + "%" for word in profession["keywords"]) + (limit,)
    with connect() as conn:
        rows = conn.execute(
            """SELECT v.id, v.title, v.city, v.salary_min, v.salary_max, v.description, v.created_at,
                      COALESCE(f.confirmed_at, v.created_at) AS confirmed_at,
                      e.company_name, e.verification_status
               FROM vacancies v LEFT JOIN employer_profiles e ON e.id=v.employer_id
               LEFT JOIN vacancy_freshness f ON f.vacancy_id=v.id
               WHERE v.status='active' AND (""" + _profession_conditions(profession) + """)
               ORDER BY v.created_at DESC LIMIT ?""",
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def list_active_vacancy_professions(limit=30):
    limit = max(1, min(int(limit), 30))
    found = []
    with connect() as conn:
        for profession in SEO_PROFESSIONS:
            params = tuple("%" + word + "%" for word in profession["keywords"])
            row = conn.execute(
                """SELECT COUNT(*) AS vacancy_count FROM vacancies v
                   WHERE v.status='active' AND (""" + _profession_conditions(profession) + ")",
                params,
            ).fetchone()
            if row and row["vacancy_count"] >= 2:
                found.append({**profession, "vacancy_count": row["vacancy_count"]})
    found.sort(key=lambda item: (-item["vacancy_count"], item["heading"]))
    return found[:limit]


def list_active_vacancy_cities(limit=100):
    """Return only cities with at least two currently published vacancies."""
    limit = max(1, min(int(limit), 500))
    with connect() as conn:
        rows = conn.execute(
            """SELECT city, COUNT(*) AS vacancy_count
               FROM vacancies
               WHERE status='active' AND TRIM(city) <> ''
               GROUP BY city
               HAVING COUNT(*) >= 2
               ORDER BY vacancy_count DESC, city ASC
               LIMIT ?""",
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


def search_web_visible_candidates(user_id, city="", query="", employment_type="", profession_area="", limit=30):
    """Search only candidates who explicitly made their profiles visible to verified employers."""
    limit = max(1, min(int(limit), 50))
    with connect() as conn:
        employer = conn.execute(
            """SELECT verification_status FROM employer_profiles
               WHERE user_id=?""",
            (int(user_id),),
        ).fetchone()
        if not employer or employer["verification_status"] != "verified":
            raise ValueError("Поиск анкет доступен только подтверждённым работодателям.")
        clauses = ["cp.visibility='employers'"]
        params = []
        if city:
            clauses.append("LOWER(cp.city) LIKE LOWER(?)")
            params.append(f"%{city.strip()[:100]}%")
        if query:
            clauses.append("(LOWER(cp.skills_text) LIKE LOWER(?) OR LOWER(cp.experience_text) LIKE LOWER(?) OR LOWER(cp.display_name) LIKE LOWER(?) OR LOWER(COALESCE(d.desired_position,'')) LIKE LOWER(?) OR LOWER(COALESCE(d.specialization,'')) LIKE LOWER(?) OR EXISTS (SELECT 1 FROM candidate_desired_positions cdp WHERE cdp.user_id=cp.user_id AND LOWER(cdp.position) LIKE LOWER(?)) OR COALESCE(wp.open_to_any,0)=1)")
            term = f"%{query.strip()[:100]}%"
            params.extend([term, term, term, term, term, term])
        if employment_type:
            clauses.append("LOWER(cp.employment_type) LIKE LOWER(?)")
            params.append(f"%{employment_type.strip()[:120]}%")
        if profession_area:
            clauses.append("COALESCE(d.profession_area, '')=?")
            params.append(profession_area[:120])
        sql = (
            "SELECT cp.user_id AS profile_user_id, cp.display_name, cp.city, cp.desired_salary_min, cp.employment_type, "
            "cp.skills_text, cp.experience_text, cp.updated_at, "
            "COALESCE(d.desired_position, '') AS desired_position, "
            "COALESCE(d.profession_area, '') AS profession_area, "
            "COALESCE(d.specialization, '') AS specialization, "
            "COALESCE(wp.open_to_any,0) AS open_to_any, "
            "CASE WHEN COALESCE(d.photo_data, '')<>'' THEN 1 ELSE 0 END AS has_photo "
            "FROM candidate_profiles cp JOIN platform_users u ON u.id=cp.user_id "
            "LEFT JOIN candidate_resume_details d ON d.user_id=cp.user_id "
            "LEFT JOIN candidate_work_preferences wp ON wp.user_id=cp.user_id "
            "WHERE u.channel='web' AND " + " AND ".join(clauses) +
            " ORDER BY cp.updated_at DESC LIMIT ?"
        )
        params.append(limit)
        rows = conn.execute(sql, tuple(params)).fetchall()
    results = [dict(row) for row in rows]
    with connect() as conn:
        for item in results:
            positions = conn.execute("SELECT position FROM candidate_desired_positions WHERE user_id=? ORDER BY sort_order, position", (item["profile_user_id"],)).fetchall()
            item["desired_positions"] = [row["position"] for row in positions]
    return results


def create_candidate_invitation(employer_user_id, candidate_user_id, vacancy_id, note=""):
    note = (note or "").strip()
    if len(note) > 1000:
        raise ValueError("Комментарий к приглашению не должен превышать 1000 символов.")
    with connect() as conn:
        employer = conn.execute(
            "SELECT id, verification_status FROM employer_profiles WHERE user_id=?",
            (int(employer_user_id),),
        ).fetchone()
        if not employer or employer["verification_status"] != "verified":
            raise ValueError("Приглашать соискателей могут только подтверждённые работодатели.")
        vacancy = conn.execute(
            "SELECT id FROM vacancies WHERE id=? AND employer_id=? AND status='active'",
            (int(vacancy_id), int(employer["id"])),
        ).fetchone()
        if not vacancy:
            raise ValueError("Выберите свою активную вакансию.")
        candidate = conn.execute(
            """SELECT cp.user_id FROM candidate_profiles cp
               JOIN platform_users u ON u.id=cp.user_id
               WHERE cp.user_id=? AND u.channel='web' AND u.role='candidate'
                 AND cp.visibility='employers'""",
            (int(candidate_user_id),),
        ).fetchone()
        if not candidate:
            raise ValueError("Эта анкета недоступна для приглашения.")
        existing_application = conn.execute(
            "SELECT id FROM applications WHERE vacancy_id=? AND candidate_user_id=?",
            (int(vacancy_id), int(candidate_user_id)),
        ).fetchone()
        if existing_application:
            raise ValueError("По этой вакансии уже есть отклик.")
        existing = conn.execute(
            "SELECT id, status FROM candidate_invitations WHERE vacancy_id=? AND candidate_user_id=?",
            (int(vacancy_id), int(candidate_user_id)),
        ).fetchone()
        if existing:
            if existing["status"] == "accepted":
                raise ValueError("Соискатель уже принял приглашение.")
            if existing["status"] == "pending":
                raise ValueError("Приглашение уже отправлено и ожидает ответа.")
            conn.execute(
                """UPDATE candidate_invitations
                   SET employer_user_id=?, note=?, status='pending', updated_at=CURRENT_TIMESTAMP,
                       created_at=CURRENT_TIMESTAMP
                   WHERE id=?""",
                (int(employer_user_id), note, int(existing["id"])),
            )
            invitation_id = int(existing["id"])
        else:
            cur = conn.execute(
                """INSERT INTO candidate_invitations
                   (vacancy_id, employer_user_id, candidate_user_id, note)
                   VALUES (?, ?, ?, ?) RETURNING id""",
                (int(vacancy_id), int(employer_user_id), int(candidate_user_id), note),
            )
            invitation_id = int(cur.fetchone()["id"])
        vacancy_title = conn.execute("SELECT title FROM vacancies WHERE id=?", (int(vacancy_id),)).fetchone()["title"]
        company = conn.execute("SELECT company_name FROM employer_profiles WHERE user_id=?", (int(employer_user_id),)).fetchone()["company_name"]
        _create_notification(
            conn, candidate_user_id, "employer_invitation",
            "Приглашение от работодателя",
            f"{company} приглашает вас рассмотреть вакансию «{vacancy_title}».",
            "/candidate#invitations"
        )
        return invitation_id


def respond_to_candidate_invitation(candidate_user_id, invitation_id, response):
    if response not in {"accepted", "declined"}:
        raise ValueError("Выберите, принять или отклонить приглашение.")
    with connect() as conn:
        invitation = conn.execute(
            """SELECT i.id, i.vacancy_id, i.employer_user_id, i.status, v.title, v.status AS vacancy_status
               FROM candidate_invitations i JOIN vacancies v ON v.id=i.vacancy_id
               WHERE i.id=? AND i.candidate_user_id=?""",
            (int(invitation_id), int(candidate_user_id)),
        ).fetchone()
        if not invitation:
            raise ValueError("Приглашение не найдено.")
        if invitation["status"] != "pending":
            raise ValueError("На это приглашение уже дан ответ.")
        if response == "accepted":
            if invitation["vacancy_status"] != "active":
                raise ValueError("Вакансия уже неактивна. Ответить на приглашение нельзя.")
            conn.execute(
                """INSERT INTO applications(vacancy_id, candidate_user_id, message, status)
                   VALUES (?, ?, ?, 'new')""",
                (int(invitation["vacancy_id"]), int(candidate_user_id),
                 "Отклик создан после принятия приглашения работодателя."),
            )
        conn.execute(
            """UPDATE candidate_invitations SET status=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND candidate_user_id=?""",
            (response, int(invitation_id), int(candidate_user_id)),
        )
        employer_user_id = int(invitation["employer_user_id"])
        if response == "accepted":
            application = conn.execute(
                "SELECT id FROM applications WHERE vacancy_id=? AND candidate_user_id=?",
                (int(invitation["vacancy_id"]), int(candidate_user_id)),
            ).fetchone()
            _create_notification(
                conn, employer_user_id, "invitation_accepted", "Приглашение принято",
                f"Соискатель принял приглашение на вакансию «{invitation['title']}».",
                f"/application/{application['id']}/messages"
            )
        else:
            _create_notification(
                conn, employer_user_id, "invitation_declined", "Приглашение отклонено",
                f"Соискатель отклонил приглашение на вакансию «{invitation['title']}».",
                "/employer"
            )
        return response


def get_web_vacancy_for_edit(user_id, vacancy_id):
    with connect() as conn:
        row = conn.execute(
            """SELECT v.id, v.title, v.city, v.description, v.salary_min, v.salary_max,
                      v.schedule, v.employment_type, v.status
               FROM vacancies v JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.id=? AND e.user_id=?""",
            (int(vacancy_id), int(user_id)),
        ).fetchone()
    if not row:
        raise ValueError("Вакансия не найдена в вашем кабинете.")
    return dict(row)


def update_web_vacancy_details(user_id, vacancy_id, title, city, description,
                               salary_min=None, salary_max=None, schedule="", employment_type=""):
    title = (title or "").strip()
    city = (city or "").strip()
    description = (description or "").strip()
    if not title or not city or not description:
        raise ValueError("Заполните должность, город и описание.")
    if is_restricted_military_recruitment(title, description):
        raise ValueError("Объявления о военной службе, СВО, ПВО, контрактном наборе и боевых должностях не принимаются в автоматическую публикацию или платное продвижение.")
    if len(title) > 180 or len(city) > 120 or len(description) > 4000:
        raise ValueError("Проверьте длину полей вакансии.")
    for value in (salary_min, salary_max):
        if value is not None and (int(value) < 0 or int(value) > 100000000):
            raise ValueError("Проверьте указанную зарплату.")
    if salary_min is not None and salary_max is not None and int(salary_max) < int(salary_min):
        raise ValueError("Максимальная зарплата не может быть меньше минимальной.")
    with connect() as conn:
        row = conn.execute(
            """SELECT v.id, e.verification_status
               FROM vacancies v JOIN employer_profiles e ON e.id=v.employer_id
               WHERE v.id=? AND e.user_id=?""",
            (int(vacancy_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Вакансия не найдена в вашем кабинете.")
        if row["verification_status"] != "verified":
            raise ValueError("Редактирование доступно после проверки компании.")
        conn.execute(
            """UPDATE vacancies
               SET title=?, city=?, description=?, salary_min=?, salary_max=?,
                   schedule=?, employment_type=?, status='pending', updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (title, city, description, salary_min, salary_max,
             (schedule or "").strip()[:120], (employment_type or "").strip()[:80],
             int(vacancy_id)),
        )
        conn.execute(
            """INSERT INTO vacancy_freshness(vacancy_id, confirmed_at)
               VALUES (?, CURRENT_TIMESTAMP)
               ON CONFLICT(vacancy_id) DO UPDATE SET confirmed_at=CURRENT_TIMESTAMP""",
            (int(vacancy_id),),
        )
        return int(vacancy_id)

def _match_words(value):
    import re
    stop = {"для", "или", "это", "как", "что", "при", "без", "есть", "опыт", "работа", "работы", "работать", "нужен", "нужна", "ищу", "ищем", "город", "руб", "рублей", "от", "до", "на", "в", "и", "с"}
    return {word for word in re.findall(r"[a-zа-яё0-9]{3,}", (value or "").casefold()) if word not in stop}


def match_vacancies_for_candidate(channel_user_id, limit=7):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        profile = conn.execute(
            "SELECT city, desired_salary_min, skills_text, experience_text FROM candidate_profiles WHERE user_id=?",
            (user["id"],),
        ).fetchone()
    if not profile:
        raise ValueError("Сначала заполните анкету: /candidate.")
    vacancies = list_active_vacancies(limit=50)
    profile_words = _match_words((profile["skills_text"] or "") + " " + (profile["experience_text"] or ""))
    ranked = []
    for vacancy in vacancies:
        score, reasons = 0, []
        city = (profile["city"] or "").strip().casefold()
        if city and vacancy.get("city") and city in vacancy["city"].casefold():
            score += 4
            reasons.append("ваш город")
        desired = profile["desired_salary_min"]
        high = vacancy.get("salary_max")
        if desired and high is not None and int(high) >= int(desired):
            score += 2
            reasons.append("зарплата подходит")
        overlap = profile_words & _match_words((vacancy.get("title") or "") + " " + (vacancy.get("description") or ""))
        if overlap:
            score += min(5, len(overlap) * 2)
            reasons.append("совпадают навыки: " + ", ".join(sorted(overlap)[:4]))
        if score:
            ranked.append({**vacancy, "match_score": score, "match_reasons": reasons})
    ranked.sort(key=lambda item: (-item["match_score"], item["title"]))
    return ranked[:max(1, min(int(limit), 15))]


def match_candidates_for_employer(channel_user_id, city="", limit=10):
    user = get_or_create_user("telegram", channel_user_id, "employer")
    with connect() as conn:
        employer = conn.execute(
            "SELECT id, verification_status FROM employer_profiles WHERE user_id=?",
            (user["id"],),
        ).fetchone()
        if not employer or employer["verification_status"] != "verified":
            raise ValueError("Подбор кандидатов доступен только подтверждённым работодателям.")
        vacancies = conn.execute(
            """SELECT title, description, city FROM vacancies
               WHERE employer_id=? AND status='active' ORDER BY created_at DESC LIMIT 20""",
            (employer["id"],),
        ).fetchall()
        candidates = conn.execute(
            """SELECT cp.display_name, cp.city, cp.desired_salary_min,
                      cp.skills_text, cp.experience_text
               FROM candidate_profiles cp
               JOIN platform_users u ON u.id=cp.user_id
               WHERE cp.visibility='employers'
                 AND (?='' OR LOWER(cp.city) LIKE LOWER(?))
               ORDER BY cp.updated_at DESC LIMIT 100""",
            (city.strip()[:100], f"%{city.strip()[:100]}%"),
        ).fetchall()
    if not vacancies:
        raise ValueError("Сначала разместите и дождитесь публикации активной вакансии.")
    ranked = []
    for candidate in candidates:
        best = None
        candidate_words = _match_words((candidate["skills_text"] or "") + " " + (candidate["experience_text"] or ""))
        for vacancy in vacancies:
            score, reasons = 0, []
            vcity = (vacancy["city"] or "").strip().casefold()
            ccity = (candidate["city"] or "").strip().casefold()
            if vcity and ccity and vcity == ccity:
                score += 4
                reasons.append("город совпадает")
            overlap = candidate_words & _match_words((vacancy["title"] or "") + " " + (vacancy["description"] or ""))
            if overlap:
                score += min(6, len(overlap) * 2)
                reasons.append("подходящие навыки: " + ", ".join(sorted(overlap)[:4]))
            if score and (best is None or score > best["match_score"]):
                best = {"match_score": score, "match_reasons": reasons, "vacancy_title": vacancy["title"]}
        if best:
            ranked.append({**dict(candidate), **best})
    ranked.sort(key=lambda item: (-item["match_score"], item["display_name"]))
    return ranked[:max(1, min(int(limit), 20))]



def telegram_matching_role(channel_user_id):
    user = get_or_create_user("telegram", channel_user_id, "candidate")
    with connect() as conn:
        if conn.execute("SELECT 1 FROM employer_profiles WHERE user_id=?", (user["id"],)).fetchone():
            return "employer"
        if conn.execute("SELECT 1 FROM candidate_profiles WHERE user_id=?", (user["id"],)).fetchone():
            return "candidate"
    return None




def save_ai_draft(user_id, role, payload):
    if role not in {"candidate", "employer"}:
        raise ValueError("Некорректный тип ИИ-черновика.")
    serialized = json.dumps(payload or {}, ensure_ascii=False)
    if len(serialized) > 12000:
        raise ValueError("Черновик слишком большой. Сократите описание.")
    with connect() as conn:
        conn.execute(
            """INSERT INTO ai_drafts(user_id, role, payload, updated_at)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 role=excluded.role, payload=excluded.payload, updated_at=CURRENT_TIMESTAMP""",
            (int(user_id), role, serialized),
        )


def get_ai_draft(user_id, role):
    with connect() as conn:
        row = conn.execute(
            "SELECT role, payload FROM ai_drafts WHERE user_id=? AND role=?",
            (int(user_id), role),
        ).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"])
    except (TypeError, ValueError):
        return None
    return {"role": row["role"], "data": payload if isinstance(payload, dict) else {}}


def delete_ai_draft(user_id):
    with connect() as conn:
        conn.execute("DELETE FROM ai_drafts WHERE user_id=?", (int(user_id),))
