import os
import requests
from flask import Flask, request

app = Flask(__name__)

TOKEN = os.environ.get("BOT_TOKEN")
API = f"https://api.telegram.org/bot{TOKEN}"

@app.route("/", methods=["GET"])
def home():
    return "VK Telegram Bot is running"

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True) or {}
    message = data.get("message", {})
    chat_id = message.get("chat", {}).get("id")
    text = message.get("text", "")

    if not chat_id:
        return "ok", 200

    if text == "/start":
        reply = "Привет! Я бот для поиска сообществ VK.\n\n/search — поиск сообществ\n/database — база сообществ"
    elif text == "/search":
        reply = "Поиск сообществ пока настраивается."
    elif text == "/database":
        reply = "База сообществ пока пуста."
    else:
        reply = "Используй /start, /search или /database."

    requests.post(f"{API}/sendMessage", json={
        "chat_id": chat_id,
        "text": reply
    }, timeout=10)

    return "ok", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
