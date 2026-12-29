
import os
import base64
import hashlib
import hmac
import secrets
import sqlite3
import csv
import io
import requests
import threading
import time
import re

from flask import Flask, request, redirect, session, render_template, send_from_directory, Response, jsonify
from html.parser import HTMLParser
from urllib.parse import urlencode, urlparse, parse_qs, unquote

from ai_assistant import ask_assistant, AssistantUnavailable
from ai_web import ai_web_bp
from ai_tools import ai_tools_bp
from security_site import security_site_bp
from city_portal import city_bp

from platform_core import (platform_bp, init_platform_db, list_active_vacancies, list_sitemap_vacancies, list_active_vacancy_cities, list_city_active_vacancies, list_active_vacancy_professions, get_seo_profession, list_profession_active_vacancies,
    save_candidate, save_employer, create_vacancy, apply_to_vacancy,
    moderate_vacancy, verify_employer, moderation_queue,
    employer_applications, candidate_applications, update_application_status, withdraw_application,
    application_employer_recipient, delete_candidate_profile,
    set_onboarding_flow, get_onboarding_flow, clear_onboarding_flow,
    candidate_dashboard, employer_dashboard, employer_vacancies,
    set_candidate_visibility, search_visible_candidates,
    employer_review_queue, reject_employer,
    create_web_account, authenticate_web_account, web_account,
    CANDIDATE_PROFESSION_AREAS, search_candidate_professions, is_valid_candidate_profession, update_web_candidate_profile, save_candidate_photo,
    get_public_employer_page, create_employer_review, list_employer_reviews_for_owner, respond_to_employer_review,
    list_pending_employer_reviews, moderate_employer_review,
    delete_candidate_photo, get_candidate_photo, apply_web_user, toggle_saved_vacancy,
    web_candidate_dashboard, create_web_vacancy, web_employer_dashboard,
    web_update_application_status, get_active_vacancy, withdraw_web_application,
    send_application_message, get_application_messages, web_update_vacancy_status,
    confirm_vacancy_freshness, report_vacancy, list_vacancy_reports, resolve_vacancy_report, get_user_notifications, save_search, list_saved_searches, delete_saved_search, search_web_visible_candidates, create_candidate_invitation, respond_to_candidate_invitation, get_web_vacancy_for_edit, update_web_vacancy_details, match_vacancies_for_candidate, match_candidates_for_employer, telegram_matching_role, create_ad_inquiry, create_ad_campaign, list_ad_campaigns, list_pending_ad_campaigns, moderate_ad_campaign, set_ad_campaign_status, list_platform_users, ban_platform_user, unban_platform_user, is_user_banned, list_registration_risk_cases, resolve_registration_risk_case)

app = Flask(__name__)
app.register_blueprint(platform_bp)
app.register_blueprint(ai_web_bp)
app.register_blueprint(ai_tools_bp)
app.register_blueprint(security_site_bp)
app.register_blueprint(city_bp)
init_platform_db()
app.secret_key = os.environ.get("APP_SECRET", secrets.token_hex(32))
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 14,
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
)


@app.after_request
def add_security_headers(response):
    """Apply browser-side security headers to every Flask response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=(self), payment=()",
    )
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    return response


_registration_attempts = {}
_registration_attempts_lock = threading.Lock()

def registration_rate_limited():
    """Basic per-IP registration throttle; detailed identity checks remain separate."""
    ip = request.remote_addr or "unknown"
    now = time.time()
    with _registration_attempts_lock:
        recent = [stamp for stamp in _registration_attempts.get(ip, []) if now - stamp < 3600]
        if len(recent) >= 8:
            _registration_attempts[ip] = recent
            return True
        recent.append(now)
        _registration_attempts[ip] = recent
        if len(_registration_attempts) > 5000:
            for key in list(_registration_attempts):
                kept = [stamp for stamp in _registration_attempts[key] if now - stamp < 3600]
                if kept:
                    _registration_attempts[key] = kept
                else:
                    _registration_attempts.pop(key, None)
    return False

TOKEN = os.environ.get("BOT_TOKEN")
API = f"https://api.telegram.org/bot{TOKEN}"

VK_CLIENT_ID = "54995135"
VK_REDIRECT_URI = "https://vk-telegram-bot-r7cg.onrender.com/callback"
VK_AUTHORIZE_URL = "https://id.vk.ru/authorize"
VK_TOKEN_URL = "https://id.vk.ru/oauth2/auth"
VK_API = "https://api.vk.com/method/"
VK_VERSION = "5.199"

DB = os.environ.get("DB_PATH", "/tmp/vk_bot.db")

SEARCH_TERMS = [
    "объявления",
    "доска объявлений",
    "барахолка",
    "куплю продам",
    "подслушано",
    "город",
    "наш город",
    "район",
    "новости города",
    "работа",
    "вакансии",
    "работа вакансии",
    "услуги",
    "частные объявления",
    "мамочки",
    "студенты",
    "авто",
    "недвижимость",
    "попутчики",
    "знакомства"
]

search_lock = threading.Lock()


def db():
    conn = sqlite3.connect(DB)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS vk_tokens (
            id INTEGER PRIMARY KEY,
            access_token TEXT,
            refresh_token TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS imported_groups (
            url TEXT PRIMARY KEY,
            name TEXT DEFAULT '',
            source TEXT DEFAULT 'TargetHunter CSV',
            imported_at INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS groups_db (
            group_id INTEGER PRIMARY KEY,
            name TEXT,
            url TEXT,
            members INTEGER,
            city TEXT,
            activity TEXT,
            can_post INTEGER,
            query TEXT,
            wall INTEGER DEFAULT -1,
            is_closed INTEGER DEFAULT -1,
            community_type TEXT DEFAULT '',
            publication_status TEXT DEFAULT 'unknown'
        )
    """)

    columns = {
        row[1] for row in conn.execute(
            "PRAGMA table_info(groups_db)"
        ).fetchall()
    }

    additions = {
        "wall": "INTEGER DEFAULT -1",
        "is_closed": "INTEGER DEFAULT -1",
        "community_type": "TEXT DEFAULT ''",
        "publication_status": "TEXT DEFAULT 'unknown'"
    }

    for name, definition in additions.items():
        if name not in columns:
            conn.execute(
                f"ALTER TABLE groups_db ADD COLUMN {name} {definition}"
            )

    conn.commit()
    return conn


def save_token(access_token, refresh_token):
    conn = db()
    conn.execute("DELETE FROM vk_tokens")
    conn.execute(
        "INSERT INTO vk_tokens VALUES (1, ?, ?)",
        (access_token, refresh_token)
    )
    conn.commit()
    conn.close()


def get_token():
    conn = db()
    row = conn.execute(
        "SELECT access_token FROM vk_tokens WHERE id=1"
    ).fetchone()
    conn.close()
    return row[0] if row else None


def vk_request(method, params):
    token = get_token()

    if not token:
        raise Exception("Сначала подключи VK командой /login.")

    params = dict(params)
    params["access_token"] = token
    params["v"] = VK_VERSION

    response = requests.get(
        VK_API + method,
        params=params,
        timeout=30
    )

    result = response.json()

    if "error" in result:
        error = result["error"]
        code = error.get("error_code")
        message = error.get("error_msg", "Ошибка VK")

        if code == 1051:
            raise Exception(
                "VK_TOKEN_PROFILE_TYPE: VK ID выдал токен для авторизации, "
                "но VK API не разрешает этому типу токена выполнять groups.search. "
                "Повторный вход и изменение scope это не исправят."
            )

        if code == 5:
            raise Exception(
                "Токен VK недействителен или истёк. "
                "Подключи VK заново командой /login."            )

        if code in (6, 9, 29):
            raise Exception(
                "VK ограничил частоту запросов. "
                "Попробуй повторить поиск позже."
            )

        raise Exception(f"VK: {message}")

    return result.get("response", {})


def city_name(group):
    city = group.get("city")

    if isinstance(city, dict):
        return city.get("title", "")

    if isinstance(city, str):
        return city

    return ""


def get_group_details(group_ids):
    result = []

    for start in range(0, len(group_ids), 500):
        batch = group_ids[start:start + 500]

        data = vk_request(
            "groups.getById",
            {
                "group_ids": ",".join(str(x) for x in batch),
                "fields": (
                    "wall,is_closed,type,members_count,"
                    "city,activity,can_post,description"
                )
            }
        )

        if isinstance(data, dict):
            data = data.get("groups", data.get("items", []))

        if isinstance(data, list):
            result.extend(data)

        time.sleep(0.35)

    return result


def publication_status(group):
    wall = group.get("wall", -1)
    can_post = group.get("can_post", -1)
    closed = group.get("is_closed", -1)

    if closed != 0:
        return "Не подходит: сообщество закрыто или статус неизвестен"

    if wall != 1:
        return "Не подходит: стена не открыта для прямых записей"

    if can_post != 1:
        return "Не подходит: VK не подтвердил право публикации"

    return (
        "КАНДИДАТ: открытая стена и публикация разрешена настройками. "
        "Отсутствие премодерации нужно проверить вручную."
    )


def save_groups(groups, query):
    conn = db()
    saved = 0

    for group in groups:
        group_id = group.get("id")

        if not group_id:
            continue

        screen_name = group.get("screen_name")

        url = (
            "https://vk.com/" + screen_name
            if screen_name
            else f"https://vk.com/club{group_id}"
        )

        can_post = group.get("can_post", -1)
        wall = group.get("wall", -1)
        closed = group.get("is_closed", -1)

        status = publication_status(group)

        conn.execute("""
            INSERT OR REPLACE INTO groups_db
            (
                group_id, name, url, members, city,
                activity, can_post, query, wall,
                is_closed, community_type, publication_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            group_id,
            group.get("name", ""),
            url,
            group.get("members_count", 0),
            city_name(group),
            group.get("activity", ""),
            can_post,
            query,
            wall,
            closed,
            group.get("type", ""),
            status
        ))

        saved += 1

    conn.commit()
    conn.close()
    return saved


def vk_search_one(query):
    found = {}

    for offset in range(0, 1000, 100):
        data = vk_request(
            "groups.search",
            {
                "q": query,
                "type": "group",
                "country_id": 1,
                "sort": 6,
                "count": 100,
                "offset": offset,
                "fields": (
                    "members_count,city,activity,can_post"
                )
            }
        )

        items = data.get("items", [])

        if not items:
            break

        for group in items:
            found[group["id"]] = query

        if len(items) < 100:
            break

        time.sleep(0.35)

    return found


class SearchResultParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self._capture = False

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        href = attrs.get("href", "")
        if "result__a" in classes and href:
            self.links.append(href)


def extract_vk_urls(urls):
    found = []
    for href in urls:
        parsed = urlparse(href)
        host = (parsed.netloc or "").lower()
        if host not in ("vk.com", "www.vk.com", "m.vk.com"):
            continue

        path = parsed.path.strip("/")
        if not path or path.startswith(("id", "photo", "video", "wall", "feed", "im", "join")):
            continue

        clean_url = f"https://vk.com/{path}"
        if clean_url not in found:
            found.append(clean_url)
    return found


def public_web_group_search(query):
    # Search public pages through independent search APIs.
    search_query = f"site:vk.com {query}"
    errors = []

    # Serper (Google results) — set SERPER_API_KEY in Render Environment.
    serper_key = os.environ.get("SERPER_API_KEY")
    if serper_key:
        try:
            response = requests.post(
                "https://google.serper.dev/search",
                json={"q": search_query, "gl": "ru", "hl": "ru", "num": 20},
                headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                timeout=25
            )
            response.raise_for_status()
            payload = response.json()
            results = payload.get("organic", [])
            urls = [item.get("link", "") for item in results]
            links = extract_vk_urls(urls)
            if links:
                return links
            errors.append("Serper: выдача без ссылок VK")
        except Exception as error:
            errors.append(f"Serper: {type(error).__name__}: {str(error)[:140]}")
    else:
        errors.append("Serper: не задан SERPER_API_KEY")

    # Brave Search API — alternative provider.
    brave_key = os.environ.get("BRAVE_API_KEY")
    if brave_key:
        try:
            response = requests.get(
                "https://api.search.brave.com/res/v1/web/search",
                params={"q": search_query, "count": 20, "country": "RU", "search_lang": "ru"},
                headers={"Accept": "application/json", "X-Subscription-Token": brave_key},
                timeout=20
            )
            response.raise_for_status()
            payload = response.json()
            results = payload.get("web", {}).get("results", [])
            urls = [item.get("url", "") for item in results]
            links = extract_vk_urls(urls)
            if links:
                return links
            errors.append("Brave: выдача без ссылок VK")
        except Exception as error:
            errors.append(f"Brave: {type(error).__name__}: {str(error)[:140]}")
    else:
        errors.append("Brave: не задан BRAVE_API_KEY")

    # Bing RSS fallback.
    try:
        response = requests.get(
            "https://www.bing.com/search",
            params={"format": "rss", "q": search_query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=12
        )
        response.raise_for_status()
        import xml.etree.ElementTree as ET
        root = ET.fromstring(response.content)
        urls = [item.findtext("link", default="") for item in root.findall(".//item")]
        links = extract_vk_urls(urls)
        if links:
            return links
        errors.append("Bing: выдача без ссылок VK")
    except Exception as error:
        errors.append(f"Bing: {type(error).__name__}: {str(error)[:140]}")

    raise Exception(" | ".join(errors))

def send_public_web_results(chat_id, terms):
    send(
        chat_id,
        "VK отклонил API-поиск. Переключаюсь на поиск по открытым "
        "страницам, которые индексируются поисковиком. "
        "Это предварительные ссылки: право прямой публикации "
        "нужно проверить в каждом сообществе."
    )

    links = []
    seen = set()

    for number, query in enumerate(terms, start=1):
        send(chat_id, f"Открытый поиск: запрос {number}/{len(terms)} — {query}")
        try:
            for url in public_web_group_search(query):
                if url not in seen:
                    seen.add(url)
                    links.append((query, url))
                if len(links) >= 500:
                    break
        except Exception as error:
            send(chat_id, f"Запрос {number}/{len(terms)} не дал ссылок: {str(error)[:220]}")

        send(chat_id, f"Готово: {number}/{len(terms)}. Найдено ссылок: {len(links)}")
        if len(links) >= 30:
            break
        time.sleep(0.2)

    if not links:
        send(
            chat_id,
            "Поисковик не вернул публичные ссылки VK. "
            "Автоматический API-поиск VK пока недоступен."
        )
        return

    send(chat_id, f"Найдено предварительных ссылок: {len(links)}")
    for query, url in links:
        send(chat_id, f"{url}\nЗапрос: {query}")


def search_worker(chat_id, terms):
    if not search_lock.acquire(blocking=False):
        send(chat_id, "Поиск уже выполняется. Дождись его завершения.")
        return

    try:
        send(
            chat_id,
            "Начинаю поиск сообществ по России. "
            "Проверяю настройки стен. Это может занять несколько минут."
        )

        all_groups = {}
        errors = 0

        for number, query in enumerate(terms, start=1):
            try:
                found = vk_search_one(query)

                for group_id, source_query in found.items():
                    all_groups[group_id] = source_query

                send(
                    chat_id,
                    f"Запрос {number}/{len(terms)}: {query}. "
                    f"Найдено уникальных сообществ: {len(all_groups)}"
                )

            except Exception as error:
                errors += 1
                if "VK_TOKEN_PROFILE_TYPE" in str(error):
                    send_public_web_results(chat_id, terms)
                    return

                send(chat_id, f"Запрос «{query}»: {error}")

            time.sleep(0.35)

        if not all_groups:
            if errors == len(terms):
                send(
                    chat_id,
                    "VK API отклонил все запросы. Перехожу к независимому "
                    "поиску публичных ссылок, без использования VK-токена."
                )
                send_public_web_results(chat_id, terms)
            else:
                send(chat_id, "По выполненным запросам сообщества не найдены.")
            return
        ids = list(all_groups.keys())
        details = get_group_details(ids)

        saved = 0
        candidates = 0

        for group in details:
            source_query = all_groups.get(group.get("id"), "")
            saved += save_groups([group], source_query)

            if (
                group.get("is_closed") == 0
                and group.get("wall") == 1
                and group.get("can_post") == 1
            ):
                candidates += 1

        send(
            chat_id,
            "Поиск завершён.\n\n"
            f"Найдено уникальных сообществ: {len(all_groups)}\n"
            f"Получено подробных карточек: {len(details)}\n"
            f"Сохранено в базе: {saved}\n"
            f"Кандидатов с открытой стеной: {candidates}\n\n"
            "Важно: кандидат ещё не означает, что запись "
            "публикуется без премодерации.\n"
            "Команда /database покажет результаты."
        )

    except Exception as error:
        send(chat_id, f"Ошибка поиска: {error}")

    finally:
        search_lock.release()



def import_vk_csv(chat_id, file_id):
    # Импортируем только публичные ссылки на сообщества; не публикуем и не рассылаем.
    meta = requests.get(
        f"{API}/getFile",
        params={"file_id": file_id},
        timeout=20
    ).json()
    if not meta.get("ok"):
        send(chat_id, "Telegram не смог получить CSV-файл.")
        return
    file_path = meta["result"]["file_path"]
    raw = requests.get(
        f"https://api.telegram.org/file/bot{TOKEN}/{file_path}",
        timeout=40
    ).content
    text_data = None
    for encoding in ("utf-8-sig", "cp1251", "utf-8"):
        try:
            text_data = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text_data is None:
        send(chat_id, "Не удалось прочитать кодировку CSV.")
        return

    reader = csv.reader(io.StringIO(text_data, newline=""))
    conn = db()
    added = 0
    scanned = 0
    for row in reader:
        for cell in row:
            value = (cell or "").strip().strip('"')
            if "vk.com/" not in value.lower():
                continue
            parsed = urlparse(value if value.startswith("http") else "https://" + value)
            host = (parsed.netloc or "").lower()
            if host not in ("vk.com", "www.vk.com", "m.vk.com"):
                continue
            path = parsed.path.strip("/")
            if not path or path.startswith(("id", "photo", "video", "wall", "feed", "im", "join")):
                continue
            url = "https://vk.com/" + path
            scanned += 1
            name = next((x.strip() for x in row if x and "vk.com/" not in x.lower()), "")
            cur = conn.execute(
                "INSERT OR IGNORE INTO imported_groups(url, name, source, imported_at) VALUES (?, ?, ?, ?)",
                (url, name[:250], "TargetHunter CSV", int(time.time()))
            )
            added += cur.rowcount
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM imported_groups").fetchone()[0]
    conn.close()
    send(chat_id, f"Импорт завершён.\nСсылок VK в файле: {scanned}\nНовых уникальных ссылок: {added}\nВсего в каталоге: {total}\n\nДля выгрузки общего файла отправь /export.")

def export_vk_csv(chat_id):
    conn = db()
    rows = conn.execute(
        "SELECT name, url, source, imported_at FROM imported_groups ORDER BY name"
    ).fetchall()
    conn.close()
    if not rows:
        send(chat_id, "Каталог пока пуст. Сначала выгрузи CSV из TargetHunter и отправь его сюда.")
        return
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Название", "Ссылка VK", "Источник", "Дата импорта"])
    for name, url, source, imported_at in rows:
        writer.writerow([name, url, source, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(imported_at or 0))])
    payload = output.getvalue().encode("utf-8-sig")
    response = requests.post(
        f"{API}/sendDocument",
        data={"chat_id": chat_id, "caption": f"Каталог VK: {len(rows)} уникальных ссылок"},
        files={"document": ("vk_communities.csv", payload, "text/csv")},
        timeout=60
    )
    if not response.ok:
        send(chat_id, "Не удалось отправить CSV. Попробуй ещё раз.")

MAIN_MENU = {
    "keyboard": [
        [{"text": "🔎 Работа"}, {"text": "👤 Анкета"}],
        [{"text": "🏢 Компания"}, {"text": "➕ Вакансия"}],
        [{"text": "📨 Отклики"}, {"text": "📥 Входящие"}],
        [{"text": "📊 Кабинет"}, {"text": "📣 Реклама"}],
        [{"text": "🌐 Сайт"}, {"text": "🤖 Помощник"}],
        [{"text": "🤝 Подбор"}, {"text": "🔍 Кандидаты"}]
    ],
    "resize_keyboard": True,
    "is_persistent": True,
    "input_field_placeholder": "Джоби · выберите раздел"
}


MENU_COMMANDS = {
    "🔎 Работа": "/jobs",
    "👤 Анкета": "/candidate",
    "🏢 Компания": "/employer",
    "➕ Вакансия": "/newvacancy",
    "📨 Отклики": "/myapplications",
    "📥 Входящие": "/applications",
    "📊 Кабинет": "/cabinet",
    "🔍 Кандидаты": "/findcandidates",
    "🌐 Сайт": "/site",
    "🤝 Подбор": "/matches",
    "🤖 Помощник": "/ai",
    "📣 Реклама": "/advertise"
}

APPLICATION_STATUS_LABELS = {
    "new": "Ожидает рассмотрения",
    "viewed": "Работодатель просмотрел отклик",
    "interview": "Приглашение на собеседование",
    "rejected": "Отказ",
    "hired": "Принят на работу",
    "withdrawn": "Отклик отозван",
}

APPLICATION_STATUS_ALIASES = {
    "новый": "new",
    "просмотрен": "viewed",
    "просмотрено": "viewed",
    "собеседование": "interview",
    "приглашение": "interview",
    "отказ": "rejected",
    "отклонён": "rejected",
    "нанят": "hired",
    "принят": "hired",
}

def application_status_label(status):
    return APPLICATION_STATUS_LABELS.get(status, "Статус уточняется")


def send(chat_id, text, reply_markup=None):
    try:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        requests.post(
            f"{API}/sendMessage",
            json=payload,
            timeout=20
        )
    except Exception:
        pass


def notify_admins_about_employer(employer_id, company_name, contact_name, applicant_id):
    admin_ids = {
        value.strip()
        for value in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(",")
        if value.strip()
    }
    message = (
        "НОВАЯ ЗАЯВКА РАБОТОДАТЕЛЯ\n\n"
        f"ID заявки: {employer_id}\n"
        f"Компания / ИП: {company_name}\n"
        f"Контактное лицо: {contact_name or 'не указано'}\n"
        f"Telegram ID заявителя: {applicant_id}\n\n"
        "Очередь: /employerqueue\n"
        f"Подтвердить: /verify {employer_id}\n"
        f"Отклонить: /rejectemployer {employer_id}"
    )
    for admin_id in admin_ids:
        send(admin_id, message)


@app.route("/advertise", methods=["GET", "POST"])
def advertise():
    error = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        try:
            inquiry_id = create_ad_inquiry(
                request.form.get("company_name", ""),
                request.form.get("contact_name", ""),
                request.form.get("contact_method", ""),
                request.form.get("placement", ""),
                request.form.get("budget", ""),
                request.form.get("message", ""),
            )
            admin_ids = {
                value.strip() for value in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(",")
                if value.strip()
            }
            notice = (
                "НОВАЯ ЗАЯВКА НА РЕКЛАМУ\n\n"
                f"Заявка №{inquiry_id}\n"
                f"Компания: {request.form.get('company_name', '')[:180]}\n"
                f"Контакт: {request.form.get('contact_name', '')[:120]}\n"
                f"Связь: {request.form.get('contact_method', '')[:180]}\n"
                f"Формат: {request.form.get('placement', '')[:80]}\n"
                f"Бюджет: {request.form.get('budget', '')[:120]}"
            )
            for admin_id in admin_ids:
                send(admin_id, notice)
            return render_template("advertise.html", submitted=True, csrf_token=csrf_token())
        except ValueError as exc:
            error = str(exc)
    return render_template("advertise.html", error=error, submitted=False, csrf_token=csrf_token())


@app.route("/advertiser", methods=["GET", "POST"])
def advertiser_portal():
    account = current_web_account()
    if not account:
        return redirect("/signin?next=/advertiser", code=303)
    error = ""
    notice = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        try:
            if request.form.get("action", "create") == "pause":
                set_ad_campaign_status(account["user_id"], int(request.form.get("campaign_id", "0")))
                notice = "Размещение приостановлено."
            else:
                campaign_id = create_ad_campaign(
                    account["user_id"], request.form.get("company_name", ""), request.form.get("title", ""),
                    request.form.get("body", ""), request.form.get("destination_url", ""),
                    request.form.get("placement", ""), request.form.get("budget", "")
                )
                admin_ids = {v.strip() for v in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(",") if v.strip()}
                message = (f"НОВАЯ РЕКЛАМНАЯ КАМПАНИЯ #{campaign_id}\\n"
                           f"{request.form.get('company_name', '')[:180]} · {request.form.get('title', '')[:100]}\\n"
                           f"Формат: {request.form.get('placement', '')[:40]}\\n"
                           f"{request.form.get('destination_url', '')[:500]}\\n/ads")
                for admin_id in admin_ids:
                    send(admin_id, message)
                notice = "Заявка отправлена на модерацию. До одобрения реклама не публикуется."
        except (ValueError, TypeError) as exc:
            error = str(exc) or "Проверьте введённые данные."
    return render_template("advertiser.html", account=account, campaigns=list_ad_campaigns(account["user_id"]),
                           error=error, notice=notice, csrf_token=csrf_token())


@app.route("/robots.txt")
def robots_txt():
    rules = """User-agent: *
Allow: /
Disallow: /admin
Disallow: /candidate
Disallow: /employer
Disallow: /advertiser
Disallow: /signin
Disallow: /register
Disallow: /account
Disallow: /notifications
Disallow: /saved-searches
Disallow: /application/
Disallow: /ai-tools
Disallow: /ai-search
Sitemap: https://vk-telegram-bot-r7cg.onrender.com/sitemap.xml
"""
    return Response(rules, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    base_url = "https://vk-telegram-bot-r7cg.onrender.com"
    urls = [base_url + "/", base_url + "/advertise"]
    for vacancy in list_sitemap_vacancies(limit=5000):
        urls.append(f"{base_url}/vacancy/{int(vacancy['id'])}")
    for city_item in list_active_vacancy_cities(limit=500):
        urls.append(f"{base_url}/rabota-v-gorode/{city_slug(city_item['city'])}")
    for profession in list_active_vacancy_professions(limit=30):
        urls.append(f"{base_url}/professiya/{profession['slug']}")
    body = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url in urls:
        body.append(f"<url><loc>{url}</loc></url>")
    body.append("</urlset>")
    return Response("\n".join(body), mimetype="application/xml")


def city_slug(value):
    translit = str.maketrans({
        "а":"a","б":"b","в":"v","г":"g","д":"d","е":"e","ё":"e","ж":"zh","з":"z","и":"i","й":"y",
        "к":"k","л":"l","м":"m","н":"n","о":"o","п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f",
        "х":"h","ц":"ts","ч":"ch","ш":"sh","щ":"shch","ъ":"","ы":"y","ь":"","э":"e","ю":"yu","я":"ya"
    })
    value = str(value or "").strip().lower().translate(translit)
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:90]


@app.route("/rabota-v-gorode/<slug>")
def city_landing(slug):
    cities = list_active_vacancy_cities(limit=100)
    city = next((item["city"] for item in cities if city_slug(item["city"]) == slug), None)
    if not city:
        return render_template("not_found.html"), 404
    vacancies = list_city_active_vacancies(city, limit=50)
    if len(vacancies) < 2:
        return render_template("not_found.html"), 404
    return render_template(
        "city_landing.html", city=city, vacancies=vacancies,
        account=current_web_account(), csrf_token=csrf_token(), slug=slug
    )


@app.route("/professiya/<slug>")
def profession_landing(slug):
    profession = get_seo_profession(slug)
    if not profession:
        return render_template("not_found.html"), 404
    vacancies = list_profession_active_vacancies(slug, limit=50)
    if len(vacancies) < 2:
        return render_template("not_found.html"), 404
    return render_template(
        "profession_landing.html", profession=profession,
        vacancies=vacancies, account=current_web_account(),
        csrf_token=csrf_token()
    )


@app.route("/")
def home():
    city = request.args.get("city", "").strip()[:100]
    query = request.args.get("q", "").strip()[:120]
    raw_salary = request.args.get("salary_from", "").strip()
    salary_from = None
    if raw_salary:
        try:
            salary_from = max(0, min(int(raw_salary), 100000000))
        except ValueError:
            salary_from = None
    vacancies = list_active_vacancies(
        city=city, query=query, salary_from=salary_from, limit=30
    )
    return render_template(
        "index.html", vacancies=vacancies, city=city,
        query=query, salary_from=salary_from, account=current_web_account(), csrf_token=csrf_token(),
        city_landings=[dict(item, slug=city_slug(item["city"])) for item in list_active_vacancy_cities(limit=12)],
        profession_landings=list_active_vacancy_professions(limit=16)
    )


def csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def valid_csrf():
    supplied = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    return bool(supplied and expected and hmac.compare_digest(supplied, expected))


def current_web_account():
    user_id = session.get("web_user_id")
    if not user_id:
        return None
    account = web_account(user_id)
    if not account or is_user_banned(user_id):
        session.clear()
        return None
    return account


def status_text(status):
    return {
        "new": "Ожидает рассмотрения",
        "viewed": "Работодатель просмотрел",
        "interview": "Приглашение на собеседование",
        "rejected": "Отказ",
        "hired": "Принят на работу",
        "withdrawn": "Отклик отозван",
        "active": "Опубликована",
        "pending": "На проверке",
        "paused": "Приостановлена",
        "closed": "Закрыта",
        "rejected": "Отклонена",
    }.get(status, "Статус уточняется")


@app.route("/api/professions", methods=["GET"])
def profession_suggestions_api():
    query = request.args.get("q", "").strip()[:80]
    professions = search_candidate_professions(query, limit=14)
    vacancies = list_active_vacancies(query=query, limit=4) if len(query) >= 2 else []
    return jsonify({
        "professions": professions,
        "vacancies": [
            {"id": item["id"], "title": item["title"], "city": item["city"],
             "salary_min": item.get("salary_min"), "salary_max": item.get("salary_max")}
            for item in vacancies
        ],
    })


@app.route("/register", methods=["GET", "POST"])
def web_register():
    error = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        started_at = session.pop("registration_started_at", 0)
        if request.form.get("website", "").strip() or not started_at or time.time() - float(started_at) < 2:
            session["registration_started_at"] = time.time()
            return render_template("register.html", error="Не удалось проверить отправку формы. Обновите страницу и попробуйте ещё раз.", csrf_token=csrf_token(), form_data=request.form), 400
        if registration_rate_limited():
            session["registration_started_at"] = time.time()
            return render_template("register.html", error="Слишком много попыток регистрации с этого подключения. Попробуйте позже.", csrf_token=csrf_token(), form_data=request.form), 429
        role = request.form.get("role", "candidate")
        password = request.form.get("password", "")
        if password != request.form.get("password_confirm", ""):
            error = "Пароли не совпадают."
        elif not request.form.get("phone", "").strip():
            error = "Укажите номер телефона."
        else:
            try:
                desired_position = request.form.get("desired_position", "").strip()
                extra_positions = [x.strip() for x in request.form.get("desired_positions", "").split(",") if x.strip()]
                open_to_any = request.form.get("open_to_any") == "1"
                if role == "candidate" and not (desired_position or extra_positions or open_to_any):
                    raise ValueError("Выберите профессию или включите «Рассмотрю любую работу».")
                for title in ([desired_position] if desired_position else []) + extra_positions:
                    if not is_valid_candidate_profession(title):
                        raise ValueError("Выберите профессии из каталога. Названия разделяйте запятыми.")
                account = create_web_account(
                    request.form.get("email", ""),
                    password,
                    role,
                    display_name=request.form.get("display_name", ""),
                    city=request.form.get("city", ""),
                    company_name=request.form.get("company_name", ""),
                    contact_name=request.form.get("contact_name", ""),
                    desired_position=desired_position,
                    desired_positions=extra_positions,
                    open_to_any=open_to_any,
                    phone=request.form.get('phone', ''),
                )
                session.clear()
                session["web_user_id"] = account["user_id"]
                session["web_role"] = account["role"]
                session.permanent = True
                session["csrf_token"] = secrets.token_urlsafe(32)
                if role == "employer":
                    message = (
                        "НОВАЯ ЗАЯВКА РАБОТОДАТЕЛЯ С САЙТА\n"
                        f"Компания: {request.form.get('company_name', '')}\n"
                        f"Контакт: {request.form.get('contact_name', '')}\n"
                        f"Email: {request.form.get('email', '')}\n"
                        "Проверка: администратор получит заявку в Telegram; очередь командой /employerqueue."
                    )
                    for admin_id in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(","):
                        if admin_id.strip():
                            try:
                                send(admin_id.strip(), message)
                            except Exception:
                                pass
                return redirect("/account", code=303)
            except ValueError as exc:
                error = str(exc)
    session["registration_started_at"] = time.time()
    return render_template("register.html", error=error, csrf_token=csrf_token(), form_data=request.form if request.method == "POST" else {})


@app.route("/signin", methods=["GET", "POST"])
def web_signin():
    error = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        account = authenticate_web_account(
            request.form.get("email", ""), request.form.get("password", "")
        )
        if account:
            session.clear()
            session["web_user_id"] = account["user_id"]
            session["web_role"] = account["role"]
            session.permanent = True
            session["csrf_token"] = secrets.token_urlsafe(32)
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url, code=303)
            return redirect("/account", code=303)
        error = "Не удалось войти. Проверьте почту и пароль."
    return render_template("signin.html", error=error, csrf_token=csrf_token())


@app.route("/logout", methods=["POST"])
def web_logout():
    if not valid_csrf():
        return "Форма устарела. Обновите страницу и попробуйте снова.", 400
    session.clear()
    return redirect("/", code=303)


@app.route("/account")
def web_account_home():
    account = current_web_account()
    if not account:
        return redirect("/signin", code=303)
    return redirect("/candidate" if account["role"] == "candidate" else "/employer", code=303)


@app.route("/candidate", methods=["GET", "POST"])
def web_candidate_portal():
    account = current_web_account()
    if not account:
        return redirect("/signin?next=/candidate", code=303)
    if account["role"] != "candidate":
        return redirect("/employer", code=303)
    error = ""
    notice = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        action = request.form.get("action", "profile")
        try:
            if action == "profile":
                raw_salary = request.form.get("desired_salary_min", "").strip()
                salary = int(raw_salary) if raw_salary else None
                update_web_candidate_profile(
                    account["user_id"],
                    request.form.get("display_name", ""),
                    request.form.get("city", ""),
                    salary,
                    request.form.get("skills_text", ""),
                    request.form.get("experience_text", ""),
                    request.form.get("visibility", "private"),
                    request.form.get("employment_type", ""),
                    request.form.get("desired_position", ""),
                    request.form.get("profession_area", ""),
                    request.form.get("specialization", ""),
                    [x.strip() for x in request.form.get("desired_positions", "").split(",") if x.strip()],
                    request.form.get("open_to_any") == "1",
                )
                notice = "Анкета сохранена."
            elif action == "photo":
                upload = request.files.get("photo")
                if not upload or not upload.filename:
                    raise ValueError("Выберите фотографию.")
                raw_photo = upload.read(2 * 1024 * 1024 + 1)
                if len(raw_photo) > 2 * 1024 * 1024:
                    raise ValueError("Фотография должна быть не больше 2 МБ.")
                if raw_photo.startswith(bytes([255, 216, 255])):
                    photo_mime = "image/jpeg"
                elif raw_photo.startswith(bytes([137]) + b"PNG\r\n\x1a\n"):
                    photo_mime = "image/png"
                elif raw_photo[:4] == b"RIFF" and raw_photo[8:12] == b"WEBP":
                    photo_mime = "image/webp"
                else:
                    raise ValueError("Файл не распознан как JPG, PNG или WebP.")
                if upload.mimetype and upload.mimetype not in {photo_mime, "application/octet-stream"}:
                    raise ValueError("Тип файла не совпадает с содержимым изображения.")
                save_candidate_photo(account["user_id"], photo_mime, base64.b64encode(raw_photo).decode("ascii"))
                notice = "Фотография обновлена."
            elif action == "delete_photo":
                delete_candidate_photo(account["user_id"])
                notice = "Фотография удалена."
            elif action == "favorite":
                saved = toggle_saved_vacancy(account["user_id"], int(request.form.get("vacancy_id", "0")))
                notice = "Вакансия добавлена в избранное." if saved else "Вакансия удалена из избранного."
            elif action == "withdraw":
                withdraw_web_application(account["user_id"], int(request.form.get("application_id", "0")))
                notice = "Отклик отозван."
            elif action == "invitation_response":
                respond_to_candidate_invitation(
                    account["user_id"], int(request.form.get("invitation_id", "0")),
                    request.form.get("response", "")
                )
                notice = "Ответ на приглашение отправлен."
        except (ValueError, TypeError) as exc:
            error = str(exc) or "Проверьте введённые данные."
    data = web_candidate_dashboard(account["user_id"])
    profile = data.get("profile") or {}
    completion_fields = [
        ("Имя", profile.get("display_name")),
        ("Желаемые профессии", profile.get("desired_positions") or profile.get("desired_position") or profile.get("open_to_any")),
        ("Профессиональная область", profile.get("profession_area")),
        ("Город", profile.get("city")),
        ("Желаемая зарплата", profile.get("desired_salary_min")),
        ("Занятость и график", profile.get("employment_type")),
        ("Навыки", profile.get("skills_text")),
        ("Опыт", profile.get("experience_text")),
    ]
    completed_count = sum(1 for _, value in completion_fields if value not in (None, ""))
    profile_progress = round(completed_count * 100 / len(completion_fields))
    profile_missing = [label for label, value in completion_fields if value in (None, "")]
    return render_template(
        "candidate.html", account=account, data=data, error=error,
        notice=notice, csrf_token=csrf_token(), status_text=status_text,
        profile_progress=profile_progress, profile_completed=completed_count,
        profile_total=len(completion_fields), profile_missing=profile_missing,
        profession_areas=CANDIDATE_PROFESSION_AREAS
    )


@app.route("/candidate/resume")
def candidate_resume_print():
    account = current_web_account()
    if not account:
        return redirect("/signin?next=/candidate/resume", code=303)
    if account["role"] != "candidate":
        return redirect("/employer", code=303)
    data = web_candidate_dashboard(account["user_id"])
    profile = data.get("profile") or {}
    return render_template("resume_print.html", account=account, profile=profile)


@app.route("/candidate/photo/<int:candidate_user_id>")
def candidate_photo(candidate_user_id):
    account = current_web_account()
    if not account:
        return "not found", 404
    photo = get_candidate_photo(candidate_user_id, account["user_id"])
    if not photo:
        return "not found", 404
    try:
        raw = base64.b64decode(photo["encoded_data"], validate=True)
    except (ValueError, TypeError):
        return "not found", 404
    return Response(
        raw, mimetype=photo["mime_type"],
        headers={"Cache-Control": "private, max-age=300", "Content-Disposition": "inline"}
    )


@app.route("/company/<int:employer_id>", methods=["GET", "POST"])
def public_company_page(employer_id):
    account = current_web_account()
    error = ""
    notice = ""
    if request.method == "POST":
        if not account or account.get("role") != "candidate":
            return redirect("/signin?next=/company/" + str(employer_id), code=303)
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        try:
            review_id = create_employer_review(
                account["user_id"], employer_id, request.form.get("review_type", ""),
                request.form.get("job_title", ""), request.form.get("employment_period", ""),
                request.form.get("rating", ""), request.form.get("pros", ""),
                request.form.get("cons", ""), request.form.get("body", ""),
                request.form.get("recommend") == "yes",
            )
            notice = "Отзыв №" + str(review_id) + " отправлен на модерацию. После проверки он появится на странице компании."
        except (ValueError, TypeError) as exc:
            error = str(exc) or "Не удалось отправить отзыв."
    data = get_public_employer_page(employer_id)
    if not data:
        return render_template("not_found.html"), 404
    return render_template("company.html", data=data, account=account, error=error,
                           notice=notice, csrf_token=csrf_token())


@app.route("/vacancy/<int:vacancy_id>")
def vacancy_detail(vacancy_id):
    vacancy = get_active_vacancy(vacancy_id)
    if not vacancy:
        return render_template("not_found.html"), 404
    account = current_web_account()
    applied = False
    saved = False
    if account and account["role"] == "candidate":
        data = web_candidate_dashboard(account["user_id"])
        applied = any(item["vacancy_id"] == vacancy_id for item in data["applications"])
        saved = any(item["id"] == vacancy_id for item in data["saved"])
    return render_template(
        "vacancy.html", vacancy=vacancy, account=account,
        applied=applied, saved=saved, csrf_token=csrf_token()
    )


@app.route("/vacancy/<int:vacancy_id>/report", methods=["POST"])
def web_report_vacancy(vacancy_id):
    account = current_web_account()
    if not account:
        return redirect("/signin?next=/vacancy/" + str(vacancy_id), code=303)
    if not valid_csrf():
        return "Форма устарела. Обновите страницу и попробуйте снова.", 400
    try:
        report_vacancy(
            account["user_id"], vacancy_id, request.form.get("reason", ""),
            request.form.get("details", "")
        )
        return render_template("notice.html", title="Жалоба отправлена",
                               message="Спасибо. Мы проверим информацию о вакансии.")
    except ValueError as exc:
        return render_template("notice.html", title="Не удалось отправить жалобу",
                               message=str(exc)), 400


@app.route("/vacancy/<int:vacancy_id>/apply", methods=["POST"])
def web_apply(vacancy_id):
    account = current_web_account()
    if not account:
        return redirect("/signin?next=/vacancy/" + str(vacancy_id), code=303)
    if account["role"] != "candidate":
        return redirect("/employer", code=303)
    if not valid_csrf():
        return "Форма устарела. Обновите страницу и попробуйте снова.", 400
    try:
        apply_web_user(account["user_id"], vacancy_id, request.form.get("message", ""))
        return redirect("/candidate?applied=1", code=303)
    except ValueError as exc:
        return render_template("notice.html", title="Не удалось отправить отклик", message=str(exc)), 400


@app.route("/saved-searches", methods=["GET", "POST"])
def web_saved_searches():
    account = current_web_account()
    if not account:
        return redirect("/signin", code=303)
    if account["role"] != "candidate":
        return redirect("/employer", code=303)
    error = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        action = request.form.get("action", "save")
        try:
            if action == "delete":
                delete_saved_search(account["user_id"], int(request.form.get("search_id", "0")))
            else:
                save_search(
                    account["user_id"], request.form.get("q", ""),
                    request.form.get("city", ""), request.form.get("salary_from", "")
                )
            return redirect("/saved-searches", code=303)
        except ValueError as exc:
            error = str(exc)
    return render_template(
        "saved_searches.html", account=account,
        searches=list_saved_searches(account["user_id"]), error=error,
        csrf_token=csrf_token()
    )


@app.route("/notifications")
def web_notifications():
    account = current_web_account()
    if not account:
        return redirect("/signin", code=303)
    data = get_user_notifications(account["user_id"], mark_read=True)
    return render_template("notifications.html", account=account, data=data)


@app.route("/application/<int:application_id>/messages", methods=["GET", "POST"])
def application_message_thread(application_id):
    account = current_web_account()
    if not account:
        return redirect("/signin", code=303)
    error = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        try:
            send_application_message(
                account["user_id"], application_id, request.form.get("body", "")
            )
            return redirect(f"/application/{application_id}/messages", code=303)
        except ValueError as exc:
            error = str(exc)
    try:
        thread = get_application_messages(account["user_id"], application_id)
    except ValueError:
        return render_template("not_found.html"), 404
    return render_template(
        "messages.html", account=account, thread=thread, error=error,
        csrf_token=csrf_token()
    )



@app.route("/employer/vacancy/<int:vacancy_id>/edit", methods=["GET", "POST"])
def web_edit_vacancy(vacancy_id):
    account = current_web_account()
    if not account:
        return redirect("/signin", code=303)
    if account["role"] != "employer":
        return redirect("/candidate", code=303)
    error = ""
    notice = ""
    try:
        vacancy = get_web_vacancy_for_edit(account["user_id"], vacancy_id)
    except ValueError:
        return render_template("not_found.html"), 404
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        raw_min = request.form.get("salary_min", "").strip()
        raw_max = request.form.get("salary_max", "").strip()
        try:
            update_web_vacancy_details(
                account["user_id"], vacancy_id,
                request.form.get("title", ""), request.form.get("city", ""),
                request.form.get("description", ""),
                int(raw_min) if raw_min else None,
                int(raw_max) if raw_max else None,
                request.form.get("schedule", ""),
                request.form.get("employment_type", "")
            )
            return redirect("/employer?updated=1", code=303)
        except (ValueError, TypeError) as exc:
            error = str(exc) or "Проверьте введённые данные."
            vacancy.update({
                "title": request.form.get("title", ""),
                "city": request.form.get("city", ""),
                "description": request.form.get("description", ""),
                "salary_min": raw_min,
                "salary_max": raw_max,
                "schedule": request.form.get("schedule", ""),
                "employment_type": request.form.get("employment_type", "")
            })
    return render_template(
        "vacancy_edit.html", account=account, vacancy=vacancy,
        error=error, notice=notice, csrf_token=csrf_token()
    )


@app.route("/employer", methods=["GET", "POST"])
def web_employer_portal():
    account = current_web_account()
    if not account:
        return redirect("/signin?next=/employer", code=303)
    if account["role"] != "employer":
        return redirect("/candidate", code=303)
    error = ""
    notice = ""
    if request.method == "POST":
        if not valid_csrf():
            return "Форма устарела. Обновите страницу и попробуйте снова.", 400
        action = request.form.get("action", "")
        try:
            if action == "vacancy":
                raw_min = request.form.get("salary_min", "").strip()
                raw_max = request.form.get("salary_max", "").strip()
                vacancy_id = create_web_vacancy(
                    account["user_id"], request.form.get("title", ""),
                    request.form.get("city", ""), request.form.get("description", ""),
                    int(raw_min) if raw_min else None,
                    int(raw_max) if raw_max else None,
                    request.form.get("schedule", ""),
                    request.form.get("employment_type", ""),
                )
                notice = f"Вакансия №{vacancy_id} отправлена на модерацию."
            elif action == "application_status":
                web_update_application_status(
                    account["user_id"], int(request.form.get("application_id", "0")),
                    request.form.get("status", "")
                )
                notice = "Статус отклика обновлён."
            elif action == "vacancy_status":
                status = web_update_vacancy_status(
                    account["user_id"], int(request.form.get("vacancy_id", "0")),
                    request.form.get("status", "")
                )
                notice = {
                    "paused": "Вакансия приостановлена.",
                    "closed": "Вакансия закрыта.",
                    "pending": "Вакансия повторно отправлена на модерацию."
                }.get(status, "Статус вакансии обновлён.")
            elif action == "confirm_freshness":
                confirm_vacancy_freshness(
                    account["user_id"], int(request.form.get("vacancy_id", "0"))
                )
                notice = "Актуальность вакансии подтверждена. Спасибо!"
            elif action == "invite_candidate":
                create_candidate_invitation(
                    account["user_id"], int(request.form.get("candidate_user_id", "0")),
                    int(request.form.get("vacancy_id", "0")), request.form.get("note", "")
                )
                notice = "Приглашение отправлено соискателю."
            elif action == "review_response":
                respond_to_employer_review(
                    account["user_id"], int(request.form.get("review_id", "0")),
                    request.form.get("response", "")
                )
                notice = "Ответ компании опубликован."
        except (ValueError, TypeError) as exc:
            error = str(exc) or "Проверьте введённые данные."
    application_status_filter = request.args.get("application_status", "").strip()
    if application_status_filter not in {"", "new", "viewed", "interview", "rejected", "hired"}:
        application_status_filter = ""
    raw_vacancy_filter = request.args.get("application_vacancy", "").strip()
    try:
        vacancy_filter = int(raw_vacancy_filter) if raw_vacancy_filter else None
    except ValueError:
        vacancy_filter = None
    data = web_employer_dashboard(account["user_id"], application_status_filter, vacancy_filter)
    candidate_city = request.args.get("candidate_city", "").strip()[:100]
    candidate_query = request.args.get("candidate_q", "").strip()[:100]
    candidate_employment = request.args.get("candidate_employment", "").strip()[:120]
    candidate_profession_area = request.args.get("candidate_profession_area", "").strip()[:120]
    candidates = []
    candidate_search_error = ""
    if data["employer"] and data["employer"]["verification_status"] == "verified":
        try:
            candidates = search_web_visible_candidates(
                account["user_id"], candidate_city, candidate_query, candidate_employment,
                candidate_profession_area
            )
        except ValueError as exc:
            candidate_search_error = str(exc)
    return render_template(
        "employer.html", account=account, data=data, error=error,
        notice=notice, csrf_token=csrf_token(), status_text=status_text,
        candidates=candidates, candidate_city=candidate_city,
        candidate_query=candidate_query, candidate_employment=candidate_employment,
        candidate_profession_area=candidate_profession_area,
        profession_areas=CANDIDATE_PROFESSION_AREAS,
        candidate_search_error=candidate_search_error,
        application_status_filter=application_status_filter,
        application_vacancy_filter=raw_vacancy_filter,
        employer_reviews=list_employer_reviews_for_owner(account["user_id"])
    )


@app.route("/login")
def login():
    verifier = secrets.token_urlsafe(64)

    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")

    state = secrets.token_urlsafe(32)

    session["verifier"] = verifier
    session["state"] = state

    params = {
        "response_type": "code",
        "client_id": VK_CLIENT_ID,
        "redirect_uri": VK_REDIRECT_URI,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256"
    }

    return redirect(
        VK_AUTHORIZE_URL + "?" + urlencode(params)
    )


@app.route("/callback")
def callback():
    code = request.args.get("code")
    state = request.args.get("state")
    device_id = request.args.get("device_id")

    if not code or state != session.get("state"):
        return "Ошибка авторизации. Попробуйте снова."

    data = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": session["verifier"],
        "redirect_uri": VK_REDIRECT_URI,
        "client_id": VK_CLIENT_ID,        "device_id": device_id,
        "state": state
    }

    try:
        result = requests.post(
            VK_TOKEN_URL,
            data=data,
            timeout=20
        ).json()

        if "access_token" not in result:
            return "VK не выдал токен. Проверьте настройки приложения."

        save_token(
            result["access_token"],
            result.get("refresh_token", "")
        )

        session.clear()

        return (
            "Авторизация VK успешна! "
            "Можно вернуться в Telegram."
        )

    except Exception:
        return "Ошибка соединения с VK."


@app.get("/sw.js")
def service_worker():
    response = send_from_directory("static", "sw.js", mimetype="application/javascript")
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/webhook", methods=["POST"])
def webhook():
    webhook_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if webhook_secret and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != webhook_secret:
        return "forbidden", 403

    data = request.get_json(silent=True) or {}
    message = data.get("message", {})

    chat_id = message.get("chat", {}).get("id")
    user_id = message.get("from", {}).get("id") or chat_id
    command = (message.get("text") or "").strip()
    command = MENU_COMMANDS.get(command, command)
    admin_ids = {value.strip() for value in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(",") if value.strip()}
    webhook_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    valid_webhook = bool(webhook_secret) and request.headers.get("X-Telegram-Bot-Api-Secret-Token") == webhook_secret
    is_admin = str(user_id) in admin_ids and valid_webhook

    if not chat_id:
        return "ok", 200

    if command == "/advertise":
        send(
            chat_id,
            "Хотите разместить рекламу на нашей площадке?\n\n"
            "Доступны рекламные размещения на сайте, в Telegram и продвижение вакансий. "
            "Оставьте заявку — обсудим аудиторию, формат, сроки и стоимость:\n"
            "https://vk-telegram-bot-r7cg.onrender.com/advertise",
            reply_markup=MAIN_MENU
        )
        return "ok", 200

    if command == "/site":
        send(chat_id, "Откройте «Джоби»: https://vk-telegram-bot-r7cg.onrender.com", reply_markup=MAIN_MENU)
        return "ok", 200

    if command.startswith("/matches"):
        try:
            role = telegram_matching_role(user_id)
            if role == "candidate":
                results = match_vacancies_for_candidate(user_id)
                if not results:
                    send(chat_id, "Пока нет подходящих вакансий. Попробуйте изменить город или навыки в анкете. Новые совпадения появятся после публикации вакансий.")
                else:
                    lines = ["Подходящие вакансии по вашей анкете:", "Подбор сейчас учитывает город, зарплату и совпадение слов в навыках/опыте."]
                    for item in results:
                        salary = f" · до {item['salary_max']} ₽" if item.get("salary_max") else ""
                        lines.append(f"\n{item['title']} — {item.get('city') or 'город не указан'}{salary}\nПочему подходит: {', '.join(item['match_reasons'])}\nОтклик: /apply {item['id']}")
                    send(chat_id, "\n".join(lines)[:3900], reply_markup=MAIN_MENU)
            elif role == "employer":
                results = match_candidates_for_employer(user_id)
                if not results:
                    send(chat_id, "Пока нет подходящих открытых анкет. Поиск учитывает только соискателей, которые разрешили показывать анкету.")
                else:
                    lines = ["Кандидаты, которые могут подойти к вашим активным вакансиям:"]
                    for item in results:
                        lines.append(f"\n{item['display_name']} · {item['city']}\nВакансия: {item['vacancy_title']}\nПочему подходит: {', '.join(item['match_reasons'])}")
                    send(chat_id, "\n".join(lines)[:3900], reply_markup=MAIN_MENU)
            else:
                send(chat_id, "Сначала создайте анкету через «Анкета» или зарегистрируйте компанию через «Компания».")
        except ValueError as error:
            send(chat_id, str(error), reply_markup=MAIN_MENU)
        return "ok", 200

    if command.startswith("/matchcandidates"):
        city = command[len("/matchcandidates"):].strip()
        try:
            items = match_candidates_for_employer(user_id, city=city)
            if not items:
                send(chat_id, "Совпадений пока нет. Проверьте город и видимость анкет соискателей.")
            else:
                lines = ["Подходящие анкеты (контакты закрыты):"]
                for item in items:
                    lines.append(f"\n{item['display_name']} · {item['city']}\nВакансия: {item['vacancy_title']}\nСовпадения: {', '.join(item['match_reasons'])}")
                send(chat_id, "\n".join(lines)[:3900])
        except ValueError as error:
            send(chat_id, str(error))
        return "ok", 200

    document = message.get("document")
    if document and (document.get("file_name", "").lower().endswith(".csv") or document.get("mime_type") == "text/csv"):
        import_vk_csv(chat_id, document.get("file_id"))
        return "ok", 200

    # Multi-step onboarding is persisted in the platform database, so a bot
    # restart does not discard an unfinished candidate/employer/vacancy form.
    active_flow = get_onboarding_flow(user_id)
    if command == "/cancel" and active_flow:
        clear_onboarding_flow(user_id)
        send(chat_id, "Заполнение отменено. Главное меню: /start", reply_markup=MAIN_MENU)
        return "ok", 200
    if active_flow and command and not command.startswith("/"):
        pass
    elif active_flow and command.startswith("/"):
        clear_onboarding_flow(user_id)
        active_flow = None

    if active_flow and not command.startswith("/"):
        flow_type = active_flow["flow_type"]
        step = int(active_flow["step"])
        payload = active_flow["payload"]
        value = command.strip()
        fields = {
            "candidate": [
                ("name", "Как вас зовут? Напишите имя."),
                ("city", "В каком городе ищете работу?"),
                ("salary", "Желаемая зарплата в рублях? Напишите число или 0, если не принципиально."),
                ("skills", "Какие у вас навыки? Можно перечислить через запятую."),
                ("experience", "Опишите опыт работы или напишите «без опыта»."),
            ],
            "employer": [
                ("company", "Название компании или ИП?"),
                ("contact", "Имя контактного лица?"),
            ],
            "vacancy": [
                ("title", "Кого ищете? Напишите должность."),
                ("city", "В каком городе вакансия?"),
                ("salary_min", "Зарплата ОТ в рублях. Если не указывать — 0."),
                ("salary_max", "Зарплата ДО в рублях. Если не указывать — 0."),
                ("description", "Опишите обязанности, требования и условия работы."),
            ],
        }
        sequence = fields[flow_type]
        key, _ = sequence[step]
        if not value:
            send(chat_id, "Ответ не должен быть пустым. Или /cancel для отмены.")
            return "ok", 200
        if key in {"salary", "salary_min", "salary_max"}:
            try:
                number = int(value.replace(" ", "").replace("₽", ""))
                if number < 0:
                    raise ValueError()
                payload[key] = number or None
            except ValueError:
                send(chat_id, "Введите целое число в рублях или 0.")
                return "ok", 200
        else:
            payload[key] = value[:4000]
        step += 1
        if step < len(sequence):
            set_onboarding_flow(user_id, flow_type, step, payload)
            send(chat_id, sequence[step][1] + "\n\n/cancel — отменить заполнение.")
            return "ok", 200
        try:
            if flow_type == "candidate":
                save_candidate(user_id, payload["name"], payload["city"], payload.get("salary"),
                               payload.get("skills", ""), payload.get("experience", ""))
                result = "Анкета сохранена. Она закрыта от работодателей по умолчанию. Найти работу: /jobs."
            elif flow_type == "employer":
                employer_id = save_employer(user_id, payload["company"], payload["contact"])
                notify_admins_about_employer(employer_id, payload["company"], payload["contact"], user_id)
                result = f"Заявка работодателя создана. ID: {employer_id}. Статус: ожидает проверки."
            else:
                low, high = payload.get("salary_min"), payload.get("salary_max")
                if low is not None and high is not None and low > high:
                    set_onboarding_flow(user_id, flow_type, 2, payload)
                    send(chat_id, "Зарплата ОТ не может быть выше зарплаты ДО. Введите зарплату ОТ заново.")
                    return "ok", 200
                vacancy_id = create_vacancy(user_id, payload["title"], payload["city"],
                                            payload["description"], low, high)
                result = f"Вакансия №{vacancy_id} отправлена на проверку. До одобрения она не появится в каталоге."
            clear_onboarding_flow(user_id)
            send(chat_id, result, reply_markup=MAIN_MENU)
        except ValueError as error:
            clear_onboarding_flow(user_id)
            send(chat_id, str(error) + "\nНачните заново через меню.", reply_markup=MAIN_MENU)
        return "ok", 200

    if command.startswith("/ai"):
        question = command[len("/ai"):].strip()
        if not question:
            send(chat_id, "ИИ-помощник «Джоби»\n\nСОИСКАТЕЛЮ:\n/ai candidate Помоги составить резюме\n/ai candidate Подготовь к собеседованию\n\nРАБОТОДАТЕЛЮ:\n/ai employer Составь вакансию продавца с графиком 2/2\n/ai employer Подготовь вопросы для собеседования\n\nМожно также написать обычный вопрос после /ai. Не отправляйте паспортные и банковские данные.")
        else:
            try:
                send(chat_id, "Готовлю ответ ИИ…")
                role = None
                if question.lower().startswith("candidate "):
                    role, question = "candidate", question[10:].strip()
                elif question.lower().startswith("employer "):
                    role, question = "employer", question[9:].strip()
                if not question:
                    raise ValueError("После указания роли добавьте вопрос.")
                answer = ask_assistant(question, role=role)
                send(chat_id, answer)
            except (AssistantUnavailable, ValueError) as error:
                send(chat_id, str(error))

    elif command.startswith("/jobs"):
        city = command[len("/jobs"):].strip()
        items = list_active_vacancies(city=city, limit=10)
        if not items:
            send(chat_id, "Пока нет опубликованных вакансий. Каталог пополняется.")
        else:
            for item in items:
                salary = ""
                if item.get("salary_min") or item.get("salary_max"):
                    salary = f"\nЗарплата: {item.get('salary_min') or 'не указана'}–{item.get('salary_max') or 'не указана'}"
                detail_url = f"https://vk-telegram-bot-r7cg.onrender.com/vacancy/{item['id']}"
                send(chat_id, f"{item['title']}\n{item.get('city') or 'Регион не указан'}{salary}\nОткрыть вакансию и откликнуться: {detail_url}\nИли отправьте /apply {item['id']}")

    elif command.startswith("/platform"):
        send(chat_id, "Платформа «Джоби» подключена.\nКаталог вакансий: /jobs\nПроверка сервиса: /platform/health")

    elif command.startswith("/cabinet"):
        candidate = candidate_dashboard(user_id)
        employer = employer_dashboard(user_id)
        sections = ["ЛИЧНЫЙ КАБИНЕТ · РАБОТА РЯДОМ"]
        if candidate["profile"]:
            p = candidate["profile"]
            sections.append(
                f"\nСОИСКАТЕЛЬ\nИмя: {p['display_name']}\nГород: {p['city']}\n"
                f"Желаемая зарплата от: {p['desired_salary_min'] or 'не указана'}\n"
                f"Видимость анкеты: {'доступна подтверждённым работодателям' if p['visibility']=='employers' else 'скрыта'}\n"
                f"Откликов: {candidate['applications']['total'] or 0} · новых: {candidate['applications']['new_count'] or 0}\n"
                "Изменить видимость: /visibility employers или /visibility private"
            )
        else:
            sections.append("\nСОИСКАТЕЛЬ\nАнкета не создана. Используйте /candidate.")
        if employer["employer"]:
            e, v = employer["employer"], employer["vacancies"]
            sections.append(
                f"\nРАБОТОДАТЕЛЬ\nКомпания: {e['company_name']}\nПроверка: {e['verification_status']}\n"
                f"Вакансий: {v['total'] or 0} · активных: {v['active_count'] or 0} · на проверке: {v['pending_count'] or 0}\n"
                f"Откликов всего: {employer['applications']}\nМои вакансии: /myvacancies\nОтклики: /applications"
            )
        else:
            sections.append("\nРАБОТОДАТЕЛЬ\nРегистрация не выполнена. Используйте /employer.")
        send(chat_id, "\n".join(sections), reply_markup=MAIN_MENU)

    elif command.startswith("/visibility"):
        parts = command.split(maxsplit=1)
        if len(parts) != 2 or parts[1] not in {"private", "employers"}:
            send(chat_id, "Настройки видимости анкеты:\n/visibility private — скрыть анкету\n/visibility employers — разрешить просмотр подтверждённым работодателям.")
        else:
            try:
                visibility = set_candidate_visibility(user_id, parts[1])
                send(chat_id, "Анкета скрыта." if visibility == "private" else "Вы разрешили подтверждённым работодателям находить вашу анкету. Контакты автоматически не раскрываются.")
            except ValueError as error:
                send(chat_id, str(error))

    elif command.startswith("/myvacancies"):
        items = employer_vacancies(user_id)
        if not items:
            send(chat_id, "Вакансий пока нет. Создать: /newvacancy")
        else:
            for item in items:
                salary = f"\nЗарплата: {item['salary_min'] or '—'}–{item['salary_max'] or '—'} ₽"
                send(chat_id, f"ВАКАНСИЯ #{item['id']} · {item['title']}\n{item['city']} · статус: {item['status']}\nОткликов: {item['applications']}{salary}")

    elif command.startswith("/findcandidates"):
        city = command[len("/findcandidates"):].strip()
        try:
            items = search_visible_candidates(user_id, city)
            if not items:
                send(chat_id, "Подходящих открытых анкет пока нет. Поиск показывает только анкеты, владельцы которых сами разрешили просмотр.")
            else:
                for item in items:
                    send(chat_id, f"{item['display_name']} · {item['city']}\nЖелаемая зарплата от: {item['desired_salary_min'] or 'не указана'} ₽\nНавыки: {item['skills_text'] or 'не указаны'}\nОпыт: {item['experience_text'] or 'не указан'}\nКонтакты скрыты; общение начинайте через отклик на вакансию.")
        except ValueError as error:
            send(chat_id, str(error))

    elif command.startswith("/myid"):
        if str(user_id) in admin_ids:
            send(chat_id, f"Ваш Telegram ID: {user_id}. Вы назначены администратором платформы.")
        else:
            send(chat_id, f"Ваш Telegram ID: {user_id}. Администраторский доступ не назначен.")

    elif command.startswith("/deletecandidate"):
        if command.strip() == "/deletecandidate CONFIRM":
            delete_candidate_profile(user_id)
            send(chat_id, "Анкета соискателя и связанные отклики удалены.")
        else:
            send(chat_id, "Чтобы удалить анкету и все связанные отклики, отправьте: /deletecandidate CONFIRM")

    elif command.startswith("/candidate"):
        parts = [part.strip() for part in command[len("/candidate"):].split("|")]
        if not command[len("/candidate"):].strip():
            set_onboarding_flow(user_id, "candidate", 0, {})
            send(chat_id, "Создадим анкету по шагам.\n\nКак вас зовут?\n/cancel — отменить.")
            return "ok", 200
        if len(parts) < 2 or not parts[0] or not parts[1]:
            send(chat_id, "Формат анкеты:\n/candidate Имя | Город | Желаемая зарплата | Навыки | Опыт\nКонтакты остаются закрытыми.")
        else:
            try:
                salary = int(parts[2]) if len(parts) > 2 and parts[2] else None
                save_candidate(user_id, parts[0], parts[1], salary,
                               parts[3] if len(parts) > 3 else "",
                               parts[4] if len(parts) > 4 else "")
                send(chat_id, "Анкета сохранена. По умолчанию она закрыта от работодателей. Для поиска вакансий: /jobs [город].")
            except ValueError:
                send(chat_id, "Зарплата должна быть целым числом в рублях.")

    elif command.startswith("/employer"):
        parts = [part.strip() for part in command[len("/employer"):].split("|")]
        if not command[len("/employer"):].strip():
            set_onboarding_flow(user_id, "employer", 0, {})
            send(chat_id, "Регистрация работодателя.\n\nНазвание компании или ИП?\n/cancel — отменить.")
            return "ok", 200
        if len(parts) < 1 or not parts[0]:
            send(chat_id, "Формат: /employer Название компании | Контактное лицо")
        else:
            employer_id = save_employer(user_id, parts[0], parts[1] if len(parts) > 1 else "")
            notify_admins_about_employer(employer_id, parts[0], parts[1] if len(parts) > 1 else "", user_id)
            send(chat_id, f"Заявка работодателя создана. ID: {employer_id}. Статус проверки: ожидает подтверждения.")

    elif command.startswith("/newvacancy"):
        parts = [part.strip() for part in command[len("/newvacancy"):].split("|")]
        if not command[len("/newvacancy"):].strip():
            set_onboarding_flow(user_id, "vacancy", 0, {})
            send(chat_id, "Создадим вакансию по шагам.\n\nКого ищете? Напишите должность.\n/cancel — отменить.")
            return "ok", 200
        if len(parts) < 5 or not parts[0] or not parts[1] or not parts[4]:
            send(chat_id, "Формат:\n/newvacancy Должность | Город | Зарплата от | Зарплата до | Описание")
        else:
            try:
                salary_min = int(parts[2]) if parts[2] else None
                salary_max = int(parts[3]) if parts[3] else None
                if salary_min is not None and salary_max is not None and salary_min > salary_max:
                    raise ValueError("Минимальная зарплата выше максимальной.")
                vacancy_id = create_vacancy(user_id, parts[0], parts[1], parts[4], salary_min, salary_max)
                send(chat_id, f"Вакансия отправлена на проверку. ID: {vacancy_id}. До одобрения она не видна в общем каталоге.")
            except ValueError as error:
                send(chat_id, str(error))

    elif command == "/apply" or command.startswith("/apply "):
        parts = command[len("/apply"):].strip().split(maxsplit=1)
        if not parts or not parts[0].isdigit():
            send(chat_id, "Формат: /apply ID_вакансии [короткое сопроводительное сообщение]")
        else:
            try:
                application_id = apply_to_vacancy(user_id, int(parts[0]), parts[1] if len(parts) > 1 else "")
                send(chat_id, f"Отклик №{application_id} отправлен работодателю. При отклике работодатель увидит имя, город, навыки и опыт из вашей анкеты.")
                recipient = application_employer_recipient(application_id)
                if recipient:
                    send(recipient["channel_user_id"], f"Новый отклик на вакансию «{recipient['title']}». Посмотреть отклики: /applications")
            except ValueError as error:
                send(chat_id, str(error))

    elif command.startswith("/applications"):
        items = employer_applications(user_id)
        if not items:
            send(chat_id, "Откликов пока нет. Они появятся здесь после откликов на ваши опубликованные вакансии.")
        else:
            for item in items:
                send(chat_id, f"Отклик #{item['id']} · {item['title']}\nКандидат: {item['display_name']}\nГород: {item['city']}\nНавыки: {item['skills_text'] or 'не указаны'}\nОпыт: {item['experience_text'] or 'не указан'}\nСообщение: {item['message'] or 'нет'}\nСтатус: {application_status_label(item['status'])}\nОбновить: /status {item['id']} просмотрен | собеседование | отказ | нанят")

    elif command.startswith("/myapplications"):
        items = candidate_applications(user_id)
        if not items:
            send(chat_id, "У вас пока нет откликов. Найдите вакансию через /jobs.")
        else:
            for item in items:
                send(chat_id, f"Отклик #{item['id']} · {item['title']}\n{item['city']}\nСтатус: {application_status_label(item['status'])}\n{('/withdraw ' + str(item['id'])) if item['status'] in ('new', 'viewed') else ''}")

    elif command.startswith("/withdraw"):
        parts = command.split()
        if len(parts) != 2 or not parts[1].isdigit():
            send(chat_id, "Формат: /withdraw ID_отклика")
        else:
            try:
                result = withdraw_application(user_id, int(parts[1]))
                send(chat_id, f"Отклик на вакансию «{result['title']}» отозван.")
                if result.get("channel_user_id"):
                    send(result["channel_user_id"], f"Кандидат отозвал отклик на вакансию «{result['title']}».")
            except ValueError as error:
                send(chat_id, str(error))

    elif command.startswith("/status"):
        parts = command.split()
        if len(parts) != 3 or not parts[1].isdigit():
            send(chat_id, "Формат: /status ID просмотрен | собеседование | отказ | нанят")
        else:
            try:
                requested_status = parts[2].lower()
                status = APPLICATION_STATUS_ALIASES.get(requested_status, requested_status)
                candidate_chat_id = update_application_status(user_id, int(parts[1]), status)
                send(chat_id, "Статус отклика обновлён.")
                send(candidate_chat_id, f"Работодатель обновил статус вашего отклика №{parts[1]}: {application_status_label(status)}.")
            except ValueError as error:
                send(chat_id, str(error))

    elif command.startswith("/employerqueue"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            queue = employer_review_queue()
            if not queue:
                send(chat_id, "Заявок работодателей на проверку нет.")
            else:
                for item in queue:
                    send(chat_id, f"РАБОТОДАТЕЛЬ #{item['id']} · {item['company_name']}\nКонтакт: {item['contact_name'] or 'не указан'}\nСтатус: {item['verification_status']}\nID/Email аккаунта: {item['channel_user_id']}\n/verify {item['id']} — подтвердить\n/rejectemployer {item['id']} — отклонить")

    elif command.startswith("/rejectemployer"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split()
            try:
                employer_user_id = reject_employer(user_id, int(parts[1]))
                send(chat_id, "Заявка работодателя отклонена.")
                if employer_user_id:
                    send(employer_user_id, "Заявка работодателя на платформе «Джоби» отклонена. Если вы считаете это ошибкой, свяжитесь с поддержкой платформы.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Формат: /rejectemployer ID")

    elif command.startswith("/moderation"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            queue = moderation_queue()
            if not queue:
                send(chat_id, "Очередь модерации пуста.")
            else:
                for item in queue:                    send(chat_id, f"Вакансия #{item['id']}: {item['title']}\n{item['company_name'] or 'Компания не указана'} · {item['city']}\nРаботодатель: {item['verification_status']}\n/verify {item['employer_id']} — подтвердить работодателя\n/approve {item['id']} — опубликовать после проверки\n/reject {item['id']} — отклонить")

    elif command.startswith("/verify"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split()
            try:
                employer_user_id = verify_employer(user_id, int(parts[1]))
                send(chat_id, "Работодатель подтверждён.")
                if employer_user_id:
                    send(employer_user_id, "Ваша компания прошла проверку на платформе «Джоби». Теперь вы можете пользоваться функциями работодателя.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Формат: /verify ID_работодателя")

    elif command.startswith("/approve") or command.startswith("/reject"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split()
            try:
                decision = "active" if parts[0] == "/approve" else "rejected"
                moderate_vacancy(user_id, int(parts[1]), decision)
                send(chat_id, "Вакансия опубликована." if decision == "active" else "Вакансия отклонена.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Укажи ID вакансии.")

    elif command.startswith("/ads"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            campaigns = list_pending_ad_campaigns()
            if not campaigns:
                send(chat_id, "Новых рекламных кампаний на модерации нет.")
            else:
                chunks = []
                for item in campaigns:
                    chunks.append(
                        f"Реклама #{item['id']} · {item['company_name']}\\n{item['title']}\\n"
                        f"{item['body'] or 'Без описания'}\\nФормат: {item['placement']} · бюджет: {item['budget'] or 'не указан'}\\n"
                        f"{item['destination_url']}\\n/adapprove {item['id']} · /adreject {item['id']}"
                    )
                send(chat_id, "\\n\\n".join(chunks)[:3900])
    elif command.startswith("/adapprove") or command.startswith("/adreject"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split(maxsplit=1)
            try:
                moderate_ad_campaign(int(parts[1]), "approved" if parts[0] == "/adapprove" else "rejected")
                send(chat_id, "Рекламная заявка обработана. Перед фактической публикацией проверьте маркировку и сведения о рекламодателе.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Укажи ID рекламной заявки.")
    elif command.startswith("/riskqueue"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            cases = list_registration_risk_cases(30)
            if not cases:
                send(chat_id, "Подозрительных регистраций на проверке нет.")
            else:
                chunks = ["Подозрительные регистрации (сигналы для проверки, не доказательство нарушения):"]
                for item in cases:
                    chunks.append(
                        f"Заявка #{item['id']} · пользователь ID {item['user_id']} · риск {item['risk_score']}/100 ({item['risk_level']})\n"
                        f"Роль: {item['role']} · email: {item.get('email') or 'нет'} · телефон: {item.get('phone_e164') or 'нет'}\n"
                        f"Компания: {item.get('company_name') or 'не указана'}\nПричины: {item['reasons']}\n"
                        f"/riskdone {item['id']}"
                    )
                send(chat_id, "\n\n".join(chunks)[:3900])
    elif command.startswith("/riskdone"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split()
            try:
                resolve_registration_risk_case(int(parts[1]), str(user_id))
                send(chat_id, "Сигнал отмечен как проверенный. Это не снимает и не накладывает блокировку.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Формат: /riskdone ID")
    elif command.startswith("/users") or command.startswith("/bans"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            users = list_platform_users(50)
            if command.startswith("/bans"):
                users = [item for item in users if item.get("banned_at")]
            if not users:
                send(chat_id, "Пользователей в списке нет.")
            else:
                lines = ["Пользователи платформы (ID — внутренний ID аккаунта):"]
                for item in users:
                    state = ("⛔ БАН: " + (item.get("ban_reason") or "без причины")) if item.get("banned_at") else "активен"
                    lines.append(f"ID {item['id']} · {item['role']} · {item.get('email') or item['channel'] + ':' + item['channel_user_id']} · {state}")
                lines.append("\\nКоманды: /ban ID причина · /unban ID · /bans")
                send(chat_id, "\\n".join(lines)[:3900])
    elif command.startswith("/ban"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split(maxsplit=2)
            try:
                if len(parts) < 2:
                    raise ValueError("Формат: /ban ID причина")
                ban_platform_user(int(parts[1]), parts[2] if len(parts) > 2 else "", str(user_id))
                send(chat_id, f"Пользователь ID {int(parts[1])} заблокирован. Доступ к сайту закрыт.")
            except (ValueError, TypeError) as error:
                send(chat_id, str(error) or "Формат: /ban ID причина")
    elif command.startswith("/unban"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split(maxsplit=1)
            try:
                if len(parts) < 2:
                    raise ValueError("Формат: /unban ID")
                unban_platform_user(int(parts[1]))
                send(chat_id, f"Пользователь ID {int(parts[1])} разблокирован.")
            except (ValueError, TypeError) as error:
                send(chat_id, str(error) or "Формат: /unban ID")
    elif command.startswith("/reviews"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            reviews = list_pending_employer_reviews()
            if not reviews:
                send(chat_id, "Новых отзывов о работодателях нет.")
            else:
                chunks = []
                for item in reviews:
                    chunks.append(
                        f"Отзыв #{item['id']} · {item['company_name']}\n"
                        f"Тип: {'работа' if item['review_type']=='work' else 'собеседование'} · Оценка: {item['rating']}/5\n"
                        f"Должность: {item['job_title'] or 'не указана'} · Период: {item['employment_period'] or 'не указан'}\n"
                        f"Плюсы: {item['pros']}\nМинусы: {item['cons'] or 'не указаны'}\n"
                        f"Текст: {item['body']}\n"
                        f"/reviewapprove {item['id']} · /reviewreject {item['id']}"
                    )
                send(chat_id, "\n\n".join(chunks)[:3900])
    elif command.startswith("/reviewapprove") or command.startswith("/reviewreject"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split()
            try:
                decision = "approved" if parts[0] == "/reviewapprove" else "rejected"
                moderate_employer_review(user_id, int(parts[1]), decision)
                send(chat_id, "Решение по отзыву сохранено.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Укажи ID отзыва.")
    elif command.startswith("/reports"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            reports = list_vacancy_reports()
            if not reports:
                send(chat_id, "Открытых жалоб нет.")
            else:
                chunks = []
                for item in reports:
                    chunks.append(
                        f"Жалоба #{item['id']} · вакансия #{item['vacancy_id']}\n"
                        f"{item['title']} — {item['city']}\n"
                        f"Причина: {item['reason']}\nКомментарий: {item['details'] or 'нет'}\n"
                        f"/reportdone {item['id']} · /reportdismiss {item['id']} · /reportremove {item['id']}"
                    )
                send(chat_id, "\n\n".join(chunks)[:3900])
    elif command.startswith("/reportdone") or command.startswith("/reportdismiss") or command.startswith("/reportremove"):
        if not is_admin:
            send(chat_id, "Команда доступна только администратору.")
        else:
            parts = command.split()
            try:
                decision = {"/reportdone": "reviewed", "/reportdismiss": "dismissed",
                            "/reportremove": "removed"}[parts[0]]
                resolve_vacancy_report(user_id, int(parts[1]), decision)
                send(chat_id, "Жалоба обработана.")
            except (ValueError, IndexError) as error:
                send(chat_id, str(error) or "Укажи ID жалобы.")
    elif command.startswith("/start"):
        send(
            chat_id,
            "Джоби — единая платформа вакансий и поиска работы.\n\n"
            "/ai вопрос — ИИ-помощник соискателям и работодателям\n"
            "/jobs [город] — посмотреть опубликованные вакансии\n"
            "/platform — информация о платформе\n"
            "/cabinet — личный кабинет соискателя и работодателя\n"
            "/myvacancies — мои вакансии\n"
            "/findcandidates [город] — поиск анкет для подтверждённых работодателей\n"
            "/visibility private|employers — управление видимостью анкеты\n"
            "/myid — показать ваш Telegram ID\n"
            "/employerqueue — очередь заявок работодателей (админ)\n/reports — очередь жалоб на вакансии (админ)\n/reviews — отзывы на модерацию (админ)\n"
            "/candidate — создать анкету соискателя\n"
            "/deletecandidate CONFIRM — удалить анкету и отклики\n"
            "/employer — регистрация работодателя\n"
            "/newvacancy — подать вакансию на проверку\n"
            "/apply ID — откликнуться на вакансию\n"
            "/applications — отклики работодателю\n"
            "/myapplications — мои отклики\n"
            "/status ID статус — обновить статус отклика\n\n"
            "Инструменты VK-сообществ:\n"
            "/login — подключить VK\n"
            "/search — широкий поиск по всем тематикам\n"
            "/search слово — поиск по своему запросу\n"
            "/database — показать базу\n"
            "/candidates — показать подходящие по настройкам группы\n"
            "/export — выгрузить общий CSV-каталог\n\n"
            "Работодателям: сначала /employer, затем /newvacancy.\n"
            "Соискателям: /candidate, затем /jobs и /apply ID.\n\n"
            "Пришли CSV из TargetHunter прямо сюда — бот объединит ссылки и уберёт дубли.",
            reply_markup=MAIN_MENU
        )

    elif command.startswith("/login"):
        send(
            chat_id,
            "Открой ссылку для подключения VK:\n"
            "https://vk-telegram-bot-r7cg.onrender.com/login"
        )

    elif command.startswith("/export"):
        export_vk_csv(chat_id)

    elif command.startswith("/search"):
        query = command[len("/search"):].strip()

        terms = [query] if query else SEARCH_TERMS

        thread = threading.Thread(
            target=search_worker,
            args=(chat_id, terms),
            daemon=True
        )
        thread.start()

    elif command.startswith("/candidates"):
        conn = db()

        rows = conn.execute("""
            SELECT name, url, members, city, activity
            FROM groups_db
            WHERE wall=1
              AND can_post=1
              AND is_closed=0
            ORDER BY members DESC
            LIMIT 30
        """).fetchall()

        conn.close()

        if not rows:
            send(
                chat_id,
                "Кандидатов пока нет. Сначала запусти /search."
            )
        else:
            for name, url, members, city, activity in rows:
                send(
                    chat_id,
                    f"{name}\n{url}\n"
                    f"Участников: {members}\n"
                    f"Город: {city or 'не указан'}\n"
                    f"Активность: {activity or 'не указана'}\n"
                    "Статус: кандидат, нужна ручная проверка."
                )

    elif command.startswith("/database"):
        conn = db()

        rows = conn.execute("""
            SELECT name, url, members, city,
                   can_post, wall, is_closed,
                   publication_status
            FROM groups_db
            ORDER BY members DESC
            LIMIT 20
        """).fetchall()

        conn.close()

        if not rows:
            send(
                chat_id,
                "База пока пуста. Используй /search."
            )
        else:
            for row in rows:
                name, url, members, city, can_post, wall, closed, status = row

                send(
                    chat_id,
                    f"{name}\n{url}\n"
                    f"Участников: {members}\n"
                    f"Город: {city or 'не указан'}\n"
                    f"can_post: {can_post}\n"
                    f"wall: {wall}\n"
                    f"Закрытая группа: {closed}\n"
                    f"{status}"
                )

    else:
        # Treat ordinary text as a direct AI-assistant message. Previously the
        # webhook only understood slash commands, so free-form messages got
        # a generic help response instead of an answer.
        if command and not command.startswith("/"):
            try:
                send(chat_id, "Принял сообщение. Готовлю ответ…")
                answer = ask_assistant(command)
                send(chat_id, answer, reply_markup=MAIN_MENU)
            except (AssistantUnavailable, ValueError) as error:
                send(chat_id, str(error), reply_markup=MAIN_MENU)
            except Exception:
                app.logger.exception("Telegram free-text AI reply failed")
                send(chat_id, "Не удалось подготовить ответ. Попробуйте ещё раз позже.", reply_markup=MAIN_MENU)
        else:
            send(
                chat_id,
                "Не понял команду. Откройте /start или задайте вопрос обычным сообщением.",
                reply_markup=MAIN_MENU
            )

    return "ok", 200


def configure_telegram_profile():
    """Set the public Telegram bot name to match the Jobbi brand."""
    if not TOKEN:
        return
    try:
        requests.post(f"{API}/setMyName", json={"name": "Джоби — работа и вакансии"}, timeout=15).raise_for_status()
        requests.post(f"{API}/setMyDescription", json={"description": "Джоби — поиск работы, вакансий и сотрудников. Найдите подходящие предложения и отклики."}, timeout=15).raise_for_status()
        requests.post(f"{API}/setMyShortDescription", json={"short_description": "Поиск работы и сотрудников"}, timeout=15).raise_for_status()
    except Exception:
        pass


def configure_telegram_commands():
    if not TOKEN:
        return
    commands = [
        {"command": "start", "description": "Главное меню"},
        {"command": "ai", "description": "ИИ-помощник"},
        {"command": "jobs", "description": "Найти опубликованные вакансии"},
        {"command": "candidate", "description": "Создать анкету соискателя"},
        {"command": "employer", "description": "Зарегистрировать работодателя"},
        {"command": "newvacancy", "description": "Подать вакансию на проверку"},
        {"command": "apply", "description": "Откликнуться на вакансию"},
        {"command": "applications", "description": "Отклики работодателю"},
        {"command": "myapplications", "description": "Мои отклики"},
        {"command": "withdraw", "description": "Отозвать свой отклик"},
        {"command": "status", "description": "Обновить статус отклика"},
        {"command": "myid", "description": "Показать Telegram ID"},
        {"command": "deletecandidate", "description": "Удалить анкету соискателя"},
        {"command": "platform", "description": "О платформе"},
        {"command": "login", "description": "Подключить VK"},
        {"command": "search", "description": "Поиск VK-сообществ"},
        {"command": "matches", "description": "Подбор вакансий или кандидатов"},
        {"command": "matchcandidates", "description": "Найти подходящие анкеты"},
        {"command": "myvacancies", "description": "Мои вакансии"},
        {"command": "cabinet", "description": "Мой кабинет"},
    ]
    try:
        requests.post(f"{API}/setMyCommands", json={"commands": commands}, timeout=15).raise_for_status()
    except Exception:
        pass


configure_telegram_profile()
configure_telegram_commands()


def configure_telegram_webhook():
    public_url = os.environ.get("WEBHOOK_PUBLIC_URL", "").strip()
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if not TOKEN or not public_url or not secret:
        return
    try:
        requests.post(
            f"{API}/setWebhook",
            json={
                "url": public_url.rstrip("/") + "/webhook",
                "secret_token": secret,
                "allowed_updates": ["message"]
            },
            timeout=15
        ).raise_for_status()
    except Exception:
        # The app still starts; hosting logs should be checked if webhook setup fails.
        pass


configure_telegram_webhook()


if __name__ == "__main__":
    db().close()
    init_platform_db()

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )