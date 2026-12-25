"""Provider-neutral AI helper for candidates and employers on Rabota Ryadom.

DeepSeek is the default provider. Set DEEPSEEK_API_KEY in the hosting
environment; OpenAI remains an optional fallback provider selected with
AI_PROVIDER=openai. Only the text explicitly submitted by the user is sent.
"""
import os
import requests

BASE_INSTRUCTIONS = """Ты — ИИ-помощник платформы «Работа рядом».
Отвечай на русском языке, конкретно, доброжелательно и структурированно.
Не выдумывай вакансии, зарплаты, законы, требования работодателей или гарантии трудоустройства.
Если нужны актуальные правовые сведения, укажи, что их нужно проверить по официальному источнику.
Не принимай решения о найме, не оценивай человека по защищённым характеристикам и не рекомендуй отказывать по ним.
Не проси паспортные данные, пароли, банковские реквизиты и другие избыточные персональные данные.
Не утверждай, что можешь просматривать внутреннюю базу платформы: доступно только сообщение пользователя в текущем запросе.
"""

ROLE_INSTRUCTIONS = {
    "candidate": """РЕЖИМ СОИСКАТЕЛЯ:
Помогай составлять и улучшать резюме, описывать опыт и навыки, готовить сопроводительные письма,
искать подходящие направления, разбирать требования вакансии и тренироваться к собеседованиям.
Не придумывай опыт, образование, навыки и достижения. Если данных не хватает, задавай один конкретный вопрос.
Подсказывай, как честно представить сильные стороны и как проверить условия работодателя.""",
    "employer": """РЕЖИМ РАБОТОДАТЕЛЯ:
Помогай писать понятные вакансии, формулировать объективные требования, описывать оплату и условия,
готовить структурированные вопросы для интервью, планы собеседований и корректные ответы кандидатам.
Не предлагай дискриминационные критерии и не принимай решения об отказе за человека.
Напоминай указывать реальную зарплату, график, обязанности и тип оформления.""",
    "general": """Если роль пользователя неясна, сначала уточни, он соискатель или работодатель, если это влияет на ответ.
В остальных случаях дай универсальный полезный ответ."""
}


class AssistantUnavailable(Exception):
    pass


def _ask_deepseek(question, instructions):
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise AssistantUnavailable(
            "DeepSeek пока не подключён: добавьте DEEPSEEK_API_KEY в настройках сервера Render. "
            "Ключ можно создать в кабинете DeepSeek API."
        )
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash").strip()
    response = requests.post(
        "https://api.deepseek.com/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": question},
            ],
            "thinking": {"type": "disabled"},
            "max_tokens": 1200,
            "stream": False,
        },
        timeout=45,
    )
    if response.status_code == 429:
        raise AssistantUnavailable("DeepSeek временно ограничил запросы. Попробуйте позже.")
    if response.status_code == 402:
        raise AssistantUnavailable("На балансе DeepSeek API недостаточно средств. Проверьте баланс и лимиты.")
    if response.status_code in (401, 403):
        raise AssistantUnavailable("DeepSeek не принял API-ключ. Проверьте DEEPSEEK_API_KEY в Render.")
    response.raise_for_status()
    payload = response.json()
    choices = payload.get("choices") or []
    answer = choices[0].get("message", {}).get("content", "") if choices else ""
    if isinstance(answer, list):
        answer = "\\n".join(
            part.get("text", "") for part in answer if isinstance(part, dict)
        )
    return str(answer or "").strip()


def _ask_openai(question, instructions):
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise AssistantUnavailable("OpenAI не подключён: требуется секрет OPENAI_API_KEY в настройках сервера.")
    model = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini").strip()
    response = requests.post(
        "https://api.openai.com/v1/responses",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "instructions": instructions,
            "input": question,
            "max_output_tokens": 900,
        },
        timeout=40,
    )
    if response.status_code == 429:
        raise AssistantUnavailable("OpenAI временно перегружен или исчерпан лимит API. Попробуйте позже.")
    response.raise_for_status()
    payload = response.json()
    chunks = []
    for item in payload.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text" and part.get("text"):
                    chunks.append(part["text"])
    return "\\n".join(chunks).strip()


def ask_assistant(question, role=None):
    question = (question or "").strip()
    if not question:
        raise ValueError("Напишите вопрос после команды /ai.")
    if len(question) > 3000:
        raise ValueError("Сообщение слишком длинное. Ограничение — 3000 символов.")
    if role not in (None, "candidate", "employer"):
        raise ValueError("Режим: candidate или employer.")

    provider = os.environ.get("AI_PROVIDER", "deepseek").strip().lower()
    instructions = BASE_INSTRUCTIONS + "\\n\\n" + ROLE_INSTRUCTIONS[role or "general"]
    try:
        if provider == "deepseek":
            answer = _ask_deepseek(question, instructions)
        elif provider == "openai":
            answer = _ask_openai(question, instructions)
        else:
            raise AssistantUnavailable(
                "Неизвестный AI_PROVIDER. Допустимые значения: deepseek или openai."
            )
        if not answer:
            raise AssistantUnavailable("ИИ не вернул текстовый ответ. Попробуйте переформулировать вопрос.")
        return answer[:3800]
    except AssistantUnavailable:
        raise
    except requests.Timeout:
        raise AssistantUnavailable("ИИ-сервис не ответил вовремя. Попробуйте ещё раз.")
    except requests.RequestException:
        raise AssistantUnavailable("Не удалось связаться с ИИ-сервисом. Проверьте доступность API и попробуйте позже.")
