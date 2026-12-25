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

VK_CLIENT_ID = os.environ.get("VK_CLIENT_ID", "54995135")
VK_REDIRECT_URI = "https://vk-telegram-bot-r7cg.onrender.com/callback"
VK_AUTHORIZE_URL = "https://id.vk.ru/authorize"
VK_TOKEN_URL = "https://id.vk.ru/oauth2/auth"

DB = "/tmp/vk_bot.db"


def save_token(access_token, refresh_token):
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS vk_tokens (
            id INTEGER PRIMARY KEY,
            access_token TEXT,
            refresh_token TEXT
        )
    """)
    conn.execute("DELETE FROM vk_tokens")
    conn.execute(
        "INSERT INTO vk_tokens VALUES (1, ?, ?)",
        (access_token, refresh_token)
    )
    conn.commit()
    conn.close()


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
        return "Ошибка авторизации. Вернитесь в Telegram и попробуйте снова."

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
        response = requests.post(
            VK_TOKEN_URL,
            data=data,
            timeout=20
        )
        result = response.json()

        if "access_token" not in result:
            return "VK не выдал токен. Проверьте настройки приложения."

        save_token(
            result["access_token"],
            result.get("refresh_token", "")
        )

        session.clear()
        return "Авторизация VK успешна! Можно вернуться в Telegram."

    except Exception:
        return "Ошибка соединения с VK. Попробуйте позже."


@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True) or {}
    message = data.get("message", {})
    chat_id = message.get("chat", {}).get("id")
    command = message.get("text", "")

    if not chat_id:
        return "ok", 200

    if command == "/start":
        reply = (
            "Привет! Я бот для поиска сообществ VK.\n\n"
            "/login — подключить VK\n"
            "/search — поиск сообществ\n"
            "/database — база сообществ"
        )

    elif command == "/login":
        reply = (
            "Для подключения VK открой ссылку:\n"
            "https://vk-telegram-bot-r7cg.onrender.com/login"
        )

    elif command == "/search":
        reply = "Сначала подключи VK командой /login."

    elif command == "/database":
        reply = "База сообществ пока пуста."

    else:
        reply = "Используй /start, /login, /search или /database."

    requests.post(
        f"{API}/sendMessage",
        json={"chat_id": chat_id, "text": reply},
        timeout=10
    )

    return "ok", 200


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
