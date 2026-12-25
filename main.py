import json
import os
import sqlite3
import time
from pathlib import Path

import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, request

app = Flask(__name__)
TOKEN = os.environ.get("BOT_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"
DB_PATH = os.environ.get("DB_PATH", "./data/rabota_ryadom.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


class PostgresConnection:
    def __init__(self, url):
        self.conn = psycopg2.connect(url)

    def execute(self, sql, params=()):
        cursor = self.conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute(sql.replace("?", "%s"), params)
        return cursor

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()



MAIN_MENU = {
    "keyboard": [
        [{"text": "🔎 Найти работу"}, {"text": "👤 Моя анкета"}],
        [{"text": "🏢 Работодателю"}, {"text": "📨 Мои отклики"}],
        [{"text": "➕ Разместить вакансию"}, {"text": "📋 Мои вакансии"}],
        [{"text": "ℹ️ Помощь"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
    "input_field_placeholder": "Выберите раздел",
}
ROLE_MENU = {
    "keyboard": [[{"text": "🙋 Я ищу работу"}], [{"text": "🏢 Я работодатель"}], [{"text": "↩️ Главное меню"}]],
    "resize_keyboard": True,
}
CANCEL = {"keyboard": [[{"text": "❌ Отмена"}]], "resize_keyboard": True}

FIELDS = {
    "candidate": [
        ("full_name", "Как к вам обращаться? Напишите имя и фамилию."),
        ("city", "В каком городе ищете работу?"),
        ("profession", "Кем хотите работать? Укажите должность или сферу."),
        ("experience", "Кратко опишите опыт. Если опыта нет — так и напишите."),
    ],
    "employer": [
        ("company", "Название компании или имя работодателя?"),
        ("city", "В каком городе находится работа?"),
        ("title", "Как называется вакансия?"),
        ("salary", "Укажите зарплату или диапазон. Можно написать «по договорённости»."),
        ("description", "Опишите обязанности и требования к кандидату."),
    ],
}


def db():
    if DATABASE_URL:
        conn = PostgresConnection(DATABASE_URL)
        conn.execute("""CREATE TABLE IF NOT EXISTS user_state (
            user_id BIGINT PRIMARY KEY, flow TEXT NOT NULL, step INTEGER NOT NULL,
            payload TEXT NOT NULL DEFAULT '{}', updated_at BIGINT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS profiles (
            user_id BIGINT PRIMARY KEY, full_name TEXT NOT NULL, city TEXT NOT NULL,
            profession TEXT NOT NULL, experience TEXT NOT NULL,
            consent INTEGER NOT NULL DEFAULT 0, created_at BIGINT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS vacancies (
            id BIGSERIAL PRIMARY KEY, employer_id BIGINT NOT NULL,
            company TEXT NOT NULL, city TEXT NOT NULL, title TEXT NOT NULL,
            salary TEXT NOT NULL, description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'published', created_at BIGINT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS applications (
            id BIGSERIAL PRIMARY KEY, vacancy_id BIGINT NOT NULL,
            candidate_id BIGINT NOT NULL, created_at BIGINT NOT NULL,
            UNIQUE(vacancy_id, candidate_id))""")
        conn.commit()
        return conn

    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS user_state (
        user_id INTEGER PRIMARY KEY, flow TEXT NOT NULL, step INTEGER NOT NULL,
        payload TEXT NOT NULL DEFAULT '{}', updated_at INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS profiles (
        user_id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, city TEXT NOT NULL,
        profession TEXT NOT NULL, experience TEXT NOT NULL,
        consent INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS vacancies (
        id INTEGER PRIMARY KEY AUTOINCREMENT, employer_id INTEGER NOT NULL,
        company TEXT NOT NULL, city TEXT NOT NULL, title TEXT NOT NULL,
        salary TEXT NOT NULL, description TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'published', created_at INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, vacancy_id INTEGER NOT NULL,
        candidate_id INTEGER NOT NULL, created_at INTEGER NOT NULL,
        UNIQUE(vacancy_id, candidate_id))""")
    conn.commit()
    return conn


def send(chat_id, text, markup=MAIN_MENU):
    if not TOKEN:
        return
    try:
        requests.post(
            f"{API}/sendMessage",
            json={"chat_id": chat_id, "text": text, "reply_markup": markup,
                  "disable_web_page_preview": True},
            timeout=15,
        ).raise_for_status()
    except requests.RequestException:
        pass


def set_state(user_id, flow, step, payload):
    conn = db()
    conn.execute(
        """INSERT INTO user_state(user_id,flow,step,payload,updated_at) VALUES(?,?,?,?,?)
           ON CONFLICT(user_id) DO UPDATE SET flow=excluded.flow,step=excluded.step,
           payload=excluded.payload,updated_at=excluded.updated_at""",
        (user_id, flow, step, json.dumps(payload, ensure_ascii=False), int(time.time())),
    )
    conn.commit()
    conn.close()


def get_state(user_id):
    conn = db()
    row = conn.execute("SELECT flow,step,payload FROM user_state WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    if not row:
        return None
    return {"flow": row["flow"], "step": row["step"], "payload": json.loads(row["payload"])}


def clear_state(user_id):
    conn = db()
    conn.execute("DELETE FROM user_state WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


def start_flow(user_id, flow, chat_id):
    set_state(user_id, flow, 0, {})
    send(chat_id, FIELDS[flow][0][1], CANCEL)


def show_jobs(chat_id, query=""):
    conn = db()
    if query:
        rows = conn.execute(
            "SELECT * FROM vacancies WHERE status='published' AND (city LIKE ? OR title LIKE ?) ORDER BY id DESC LIMIT 8",
            (f"%{query}%", f"%{query}%"),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM vacancies WHERE status='published' ORDER BY id DESC LIMIT 8"
        ).fetchall()
    conn.close()
    if not rows:
        send(chat_id, "Пока нет подходящих опубликованных вакансий. Попробуйте позже.", MAIN_MENU)
        return
    send(chat_id, f"Найдено вакансий: {len(rows)}. Чтобы откликнуться, отправьте команду /apply ID вакансии.", MAIN_MENU)
    for row in rows:
        send(chat_id, f"Вакансия #{row['id']} — {row['title']}\nКомпания: {row['company']}\nГород: {row['city']}\nЗарплата: {row['salary']}\n\n{row['description'][:700]}\n\nОтклик: /apply {row['id']}", MAIN_MENU)


def handle_flow(chat_id, user_id, text, state):
    flow, step, payload = state["flow"], state["step"], state["payload"]
    fields = FIELDS.get(flow, [])
    if flow in FIELDS and step < len(fields):
        key, _ = fields[step]
        payload[key] = text[:3000]
        next_step = step + 1
        if next_step < len(fields):
            set_state(user_id, flow, next_step, payload)
            send(chat_id, fields[next_step][1], CANCEL)
            return
        set_state(user_id, flow + "_confirm", 0, payload)
        if flow == "candidate":
            summary = (
                "Проверьте анкету:\n"
                f"Имя: {payload['full_name']}\nГород: {payload['city']}\n"
                f"Желаемая работа: {payload['profession']}\nОпыт: {payload['experience']}\n\n"
                "Анкета будет скрыта от работодателей, пока вы отдельно не согласитесь на её передачу. "
                "Сохранить анкету?"
            )
            send(chat_id, summary, {"keyboard": [[{"text": "✅ Да, сохранить"}, {"text": "❌ Не сохранять"}]], "resize_keyboard": True})
        else:
            summary = (
                "Проверьте вакансию:\n"
                f"Компания: {payload['company']}\nГород: {payload['city']}\n"
                f"Должность: {payload['title']}\nЗарплата: {payload['salary']}\n"
                f"Описание: {payload['description']}\n\nОпубликовать вакансию?"
            )
            send(chat_id, summary, {"keyboard": [[{"text": "✅ Опубликовать"}, {"text": "❌ Отменить"}]], "resize_keyboard": True})
        return

    if flow == "candidate_confirm":
        if text == "✅ Да, сохранить":
            conn = db()
            conn.execute(
                """INSERT INTO profiles(user_id,full_name,city,profession,experience,consent,created_at)
                   VALUES(?,?,?,?,?,0,?)
                   ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name,
                   city=excluded.city,profession=excluded.profession,experience=excluded.experience,
                   consent=0,created_at=excluded.created_at""",
                (user_id, payload["full_name"], payload["city"], payload["profession"], payload["experience"], int(time.time())),
            )
            conn.commit()
            conn.close()
            send(chat_id, "Анкета сохранена. Она приватная: работодателям не показывается без отдельного согласия.", MAIN_MENU)
        else:
            send(chat_id, "Анкета не сохранена.", MAIN_MENU)
        clear_state(user_id)
        return

    if flow == "employer_confirm":
        if text == "✅ Опубликовать":
            conn = db()
            cur = conn.execute(
                """INSERT INTO vacancies(employer_id,company,city,title,salary,description,status,created_at)
                   VALUES(?,?,?,?,?,?,'published',?) RETURNING id""",
                (user_id, payload["company"], payload["city"], payload["title"], payload["salary"], payload["description"], int(time.time())),
            )
            vacancy_id = cur.fetchone()["id"]
            conn.commit()
            conn.close()
            send(chat_id, f"Вакансия опубликована. Её номер: #{vacancy_id}.", MAIN_MENU)
        else:
            send(chat_id, "Публикация отменена. Данные не сохранены.", MAIN_MENU)
        clear_state(user_id)


@app.route("/")
def health():
    return "Работа рядом — Telegram bot is running", 200


@app.route("/webhook", methods=["POST"])
def webhook():
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if secret and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
        return "forbidden", 403
    update = request.get_json(silent=True) or {}
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    user = message.get("from") or {}
    chat_id, user_id = chat.get("id"), user.get("id")
    text = (message.get("text") or "").strip()
    if not chat_id or not user_id or not text:
        return "ok", 200

    if text.startswith("/start"):
        clear_state(user_id)
        send(chat_id, "Работа рядом\n\nЕдиная площадка для поиска работы и найма сотрудников. Выберите, что вам нужно.", ROLE_MENU)
    elif text in ("↩️ Главное меню", "/menu"):
        clear_state(user_id)
        send(chat_id, "Главное меню «Работа рядом».", MAIN_MENU)
    elif text in ("❌ Отмена", "/cancel"):
        clear_state(user_id)
        send(chat_id, "Действие отменено.", MAIN_MENU)
    elif text in ("🙋 Я ищу работу", "👤 Моя анкета"):
        start_flow(user_id, "candidate", chat_id)
    elif text in ("🏢 Я работодатель", "🏢 Работодателю", "➕ Разместить вакансию"):
        start_flow(user_id, "employer", chat_id)
    elif text == "🔎 Найти работу" or text == "/jobs":
        send(chat_id, "Напишите город или должность для поиска вакансий. Чтобы показать все вакансии, отправьте «все».", CANCEL)
        set_state(user_id, "job_search", 0, {})
    elif text == "📨 Мои отклики":
        conn = db()
        rows = conn.execute(
            """SELECT a.id,v.title,v.company,v.city,a.created_at FROM applications a
               JOIN vacancies v ON v.id=a.vacancy_id WHERE a.candidate_id=? ORDER BY a.id DESC LIMIT 20""",
            (user_id,),
        ).fetchall()
        conn.close()
        if rows:
            send(chat_id, "Ваши отклики:\n" + "\n".join([f"#{r['id']} — {r['title']} / {r['company']} ({r['city']})" for r in rows]), MAIN_MENU)
        else:
            send(chat_id, "У вас пока нет откликов.", MAIN_MENU)
    elif text == "📋 Мои вакансии":
        conn = db()
        rows = conn.execute("SELECT id,title,city,salary FROM vacancies WHERE employer_id=? ORDER BY id DESC LIMIT 20", (user_id,)).fetchall()
        conn.close()
        if rows:
            send(chat_id, "Ваши вакансии:\n" + "\n".join([f"#{r['id']} — {r['title']} | {r['city']} | {r['salary']}" for r in rows]), MAIN_MENU)
        else:
            send(chat_id, "Вы ещё не размещали вакансии.", MAIN_MENU)
    elif text == "ℹ️ Помощь" or text == "/help":
        send(chat_id, "Соискатель: заполните анкету и ищите вакансии. Работодатель: создайте и подтвердите вакансию. Анкеты соискателей приватны по умолчанию. Отклик: /apply ID. Команды: /start, /menu, /jobs, /apply ID, /cancel.", MAIN_MENU)
    elif text.startswith("/apply"):
        parts = text.split(maxsplit=1)
        if len(parts) != 2 or not parts[1].isdigit():
            send(chat_id, "Формат: /apply ID вакансии", MAIN_MENU)
        else:
            conn = db()
            vacancy = conn.execute("SELECT id FROM vacancies WHERE id=? AND status='published'", (int(parts[1]),)).fetchone()
            if not vacancy:
                send(chat_id, "Вакансия не найдена или уже недоступна.", MAIN_MENU)
            else:
                try:
                    conn.execute("INSERT INTO applications(vacancy_id,candidate_id,created_at) VALUES(?,?,?)", (vacancy["id"], user_id, int(time.time())))
                    conn.commit()
                    send(chat_id, "Отклик принят. Работодатель сможет увидеть его в следующем обновлении кабинета.", MAIN_MENU)
                except (sqlite3.IntegrityError, psycopg2.IntegrityError):
                    send(chat_id, "Вы уже откликались на эту вакансию.", MAIN_MENU)
            conn.close()
    else:
        state = get_state(user_id)
        if state and state["flow"] == "job_search":
            clear_state(user_id)
            show_jobs(chat_id, "" if text.lower() == "все" else text)
        elif state:
            handle_flow(chat_id, user_id, text, state)
        else:
            send(chat_id, "Выберите действие в меню или отправьте /start.", MAIN_MENU)
    return "ok", 200


def configure_telegram():
    if not TOKEN:
        return
    commands = [
        {"command": "start", "description": "Открыть Работа рядом"},
        {"command": "menu", "description": "Главное меню"},
        {"command": "jobs", "description": "Найти вакансии"},
        {"command": "help", "description": "Помощь"},
        {"command": "cancel", "description": "Отменить действие"},
    ]
    try:
        requests.post(f"{API}/setMyCommands", json={"commands": commands}, timeout=15).raise_for_status()
    except requests.RequestException:
        pass
    public_url = os.environ.get("WEBHOOK_PUBLIC_URL", "").strip()
    webhook_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if public_url and webhook_secret:
        try:
            requests.post(
                f"{API}/setWebhook",
                json={"url": public_url.rstrip("/") + "/webhook",
                      "secret_token": webhook_secret, "allowed_updates": ["message"]},
                timeout=15,
            ).raise_for_status()
        except requests.RequestException:
            pass


with app.app_context():
    conn = db()
    conn.close()
configure_telegram()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
