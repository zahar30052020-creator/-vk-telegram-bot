
import os
import base64
import hashlib
import secrets
import sqlite3
import csv
import io
import requests
import threading
import time

from flask import Flask, request, redirect, session
from html.parser import HTMLParser
from urllib.parse import urlencode, urlparse, parse_qs, unquote

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET", secrets.token_hex(32))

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
                "Подключи VK заново командой /login."
            )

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
        [{"text": "🔍 Поиск VK-групп"}, {"text": "📊 База VK"}],
        [{"text": "🎯 Подходящие группы"}, {"text": "🔗 Подключить VK"}],
        [{"text": "📤 Экспорт CSV"}, {"text": "❓ Помощь"}]
    ],
    "resize_keyboard": True,
    "is_persistent": True,
    "input_field_placeholder": "Выберите действие"
}

MENU_COMMANDS = {
    "🔍 Поиск VK-групп": "/search",
    "📊 База VK": "/database",
    "🎯 Подходящие группы": "/candidates",
    "🔗 Подключить VK": "/login",
    "📤 Экспорт CSV": "/export",
    "❓ Помощь": "/start"
}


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


@app.route("/")
def home():
    return "VK Telegram Bot is running"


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
        "client_id": VK_CLIENT_ID,
        "device_id": device_id,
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


@app.route("/webhook", methods=["POST"])
def webhook():
    webhook_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if webhook_secret and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != webhook_secret:
        return "forbidden", 403

    data = request.get_json(silent=True) or {}
    message = data.get("message", {})

    chat_id = message.get("chat", {}).get("id")
    command = (message.get("text") or "").strip()
    command = MENU_COMMANDS.get(command, command)

    if not chat_id:
        return "ok", 200

    document = message.get("document")
    if document and (document.get("file_name", "").lower().endswith(".csv") or document.get("mime_type") == "text/csv"):
        import_vk_csv(chat_id, document.get("file_id"))
        return "ok", 200

    if command.startswith("/start"):
        send(
            chat_id,
            "Бот для поиска VK-сообществ по России.\n\n"
            "/login — подключить VK\n"
            "/search — широкий поиск по всем тематикам\n"
            "/search слово — поиск по своему запросу\n"
            "/database — показать базу\n"
            "/candidates — показать подходящие по настройкам группы\n"
            "/export — выгрузить общий CSV-каталог\n\n"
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
        send(
            chat_id,
            "Используй /start, /login, /search, "
            "/database или /candidates."
        )

    return "ok", 200


def configure_telegram_commands():
    if not TOKEN:
        return
    commands = [
        {"command": "start", "description": "Главное меню"},
        {"command": "login", "description": "Подключить VK"},
        {"command": "search", "description": "Поиск VK-сообществ"},
        {"command": "database", "description": "База VK"},
        {"command": "candidates", "description": "Подходящие группы"},
        {"command": "export", "description": "Экспорт CSV"},
    ]
    try:
        requests.post(f"{API}/setMyCommands", json={"commands": commands}, timeout=15).raise_for_status()
    except Exception:
        pass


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
        pass


configure_telegram_commands()
configure_telegram_webhook()


if __name__ == "__main__":
    db().close()

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
