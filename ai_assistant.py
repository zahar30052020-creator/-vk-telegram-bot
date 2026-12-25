"""OpenAI-powered assistant for the Rabota Ryadom platform.

Requires OPENAI_API_KEY. No candidate/employer profile is sent automatically:
the assistant receives only the text the user explicitly sends with /ai.
"""
import os
import requests

SYSTEM_INSTRUCTIONS = """Ты — ИИ-помощник платформы «Работа рядом».
Помогай соискателям улучшать резюме, готовиться к собеседованиям и понимать
условия вакансий; работодателям — составлять ясные вакансии и улучшать
описания требований. Отвечай на русском, конкретно и структурированно.
Не выдумывай вакансии, зарплаты, законы или гарантии трудоустройства.
Если нужны актуальные правовые сведения, укажи, что их нужно проверить по
официальному источнику. Не принимай решения о найме и не рекомендуй
отказывать человеку по защищённым характеристикам. Не проси присылать
паспортные данные, пароли, банковские реквизиты или лишние персональные
данные. Напоминай, что окончательное решение принимает человек.
Не утверждай, что можешь просматривать внутреннюю базу вакансий или анкеты:
у тебя есть только сообщение пользователя в текущем запросе.
"""


class AssistantUnavailable(Exception):
    pass


def ask_assistant(question):
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise AssistantUnavailable("ИИ пока не подключён: администратору нужно добавить OPENAI_API_KEY в настройки сервера.")
    question = (question or "").strip()
    if not question:
        raise ValueError("Напишите вопрос после команды /ai.")
    if len(question) > 3000:
        raise ValueError("Сообщение слишком длинное. Ограничение — 3000 символов.")

    model = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini").strip()
    try:
        response = requests.post(
            "https://api.openai.com/v1/responses",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "instructions": SYSTEM_INSTRUCTIONS,
                "input": question,
                "max_output_tokens": 700,
            },
            timeout=40,
        )
        if response.status_code == 429:
            raise AssistantUnavailable("ИИ временно перегружен или исчерпан лимит API. Попробуйте позже.")
        response.raise_for_status()
        payload = response.json()
        chunks = []
        for item in payload.get("output", []):
            if item.get("type") == "message":
                for part in item.get("content", []):
                    if part.get("type") == "output_text" and part.get("text"):
                        chunks.append(part["text"])
        answer = "\n".join(chunks).strip()
        if not answer:
            raise AssistantUnavailable("ИИ не вернул текстовый ответ. Попробуйте переформулировать вопрос.")
        return answer[:3800]
    except AssistantUnavailable:
        raise
    except requests.RequestException:
        raise AssistantUnavailable("Не удалось связаться с ИИ-сервисом. Попробуйте позже.")
