import os
import base64
import hashlib
import secrets
import sqlite3
import requests

from flask import Flask, request, redirect, session
from urllib.parse import urlencode

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET", secrets.token_hex(32))

TOKEN = os.environ.get("BOT_TOKEN")
API = f"https://api.telegram.org/bot{TOKEN}"

VK_CLIENT_ID = "54995135"
VK_REDIRECT_URI = "https://vk-telegram-bot-r7cg.onrender.com/callback"
VK_AUTHORIZE_URL = "https://id.vk.ru/authorize"
VK_TOKEN_URL = "https://id.vk.ru/oauth2/auth"
VK_API = "https://api.vk.com/method/"

DB = "/tmp/vk_bot.db"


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
        CREATE TABLE IF NOT EXISTS groups_db (
            group_id INTEGER PRIMARY KEY,
            name TEXT,
            url TEXT,
            members INTEGER,
            city TEXT,
            activity TEXT,
            can_post INTEGER,
            query TEXT
        )
    """)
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


def vk_search(query):
    token = get_token()
    if not token:
        raise Exception("Сначала подключи VK командой /login.")

    conn = db()
    found = 0

    for offset in range(0, 1000, 100):
        response = requests.get(
            VK_API + "groups.search",
            params={
                "q": query,
                "type": "group",
                "sort": 6,
                "count": 100,
                "offset": offset,
                "fields": "members_count,city,activity,can_post",
                "access_token": token,
                "v": "5.199"
            },
            timeout=25
        ).json()

        if "error" in response:
            raise Exception(response["error"].get("error_msg", "Ошибка VK"))

        items = response.get("response", {}).get("items", [])

        if not items:
            break

        for group in items:
            group_id = group["id"]
            screen_name = group.get("screen_name")
            url = (
                "https://vk.com/" + screen_name
                if screen_name
                else f"https://vk.com/club{group_id}"
            )

            city = group.get("city", {}).get("title", "")
            can_post = group.get("can_post")

            conn.execute("""
                INSERT OR REPLACE INTO groups_db
                (group_id, name, url, members, city, activity, can_post, query)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                group_id,
                group.get("name", ""),
                url,
                group.get("members_count", 0),
                city,
                group.get("activity", ""),
                can_post if can_post is not None else -1,
                query
            ))
            found += 1

        conn.commit()

        if len(items) < 100:
            break

    conn.close()
    return found


def send(chat_id, text):
    requests.post(
        f"{API}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True
        },
        timeout=15
    )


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

    return redirect(VK_AUTHORIZE_URL + "?" + urlencode(params))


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
            VK_TOKEN_URL, data=data, timeout=20
        ).json()

        if "access_token" not in result:
            return "VK не выдал токен. Проверьте настройки приложения."

        save_token(
            result["access_token"],
            result.get("refresh_token", "")
        )
        session.clear()
        return "Авторизация VK успешна! Можно вернуться в Telegram."

    except Exception:
        return "Ошибка соединения с VK."


@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True) or {}
    message = data.get("message", {})
    chat_id = message.get("chat", {}).get("id")
    command = message.get("text", "").strip()

    if not chat_id:
        return "ok", 200

    if command.startswith("/start"):
        reply = (
            "Бот для поиска сообществ VK.\n\n"
            "/login — подключить VK\n"
            "/search запрос — искать сообщества\n"
            "/database — показать базу"
        )
        send(chat_id, reply)

    elif command.startswith("/login"):
        send(
            chat_id,
            "Открой ссылку для подключения VK:\n"
            "https://vk-telegram-bot-r7cg.onrender.com/login"
        )

    elif command.startswith("/search"):
        query = command[len("/search"):].strip()

        if not query:
            send(
                chat_id,
                "Напиши запрос после команды.\n"
                "Например: /search работа курьер"
            )
        else:
            send(chat_id, f"Ищу сообщества по запросу: {query}")

            try:
                count = vk_search(query)
                send(
                    chat_id,
                    f"Поиск завершён. Найдено и сохранено: {count} сообществ.\n"
                    "Команда /database покажет результаты."
                )
            except Exception as error:
                send(chat_id, f"Ошибка поиска: {error}")

    elif command.startswith("/database"):
        conn = db()
        rows = conn.execute("""
            SELECT name, url, members, city, can_post
            FROM groups_db
            ORDER BY members DESC
            LIMIT 10
        """).fetchall()
        conn.close()

        if not rows:
            send(chat_id, "База пока пуста. Используй /search работа")
        else:
            for name, url, members, city, can_post in rows:
                if can_post == 1:
                    status = "Публикация разрешена настройками; модерация не проверена"
                elif can_post == 0:
                    status = "Публикация закрыта"
                else:
                    status = "Возможность публикации неизвестна"

                send(
                    chat_id,
                    f"{name}\n{url}\n"
                    f"Участников: {members}\n"
                    f"Город: {city or 'не указан'}\n"
                    f"{status}"
                )

    else:
        send(chat_id, "Используй /start, /login, /search или /database")

    return "ok", 200


if __name__ == "__main__":
    db().close()
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
