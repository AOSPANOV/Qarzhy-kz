from __future__ import annotations

import json
import os
from typing import Any, Callable
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

_FAQ = {
    "ru": {
        "start": "Здравствуйте! Это справочный бот учебного проекта Qarzhy KZ. Он отвечает на вопросы о приложении, но не работает с финансовыми операциями. Не отправляйте сюда суммы, выписки, данные карт или пароли.",
        "help": "Можно спросить о назначении проекта, возможностях, импорте CSV, валютах, хранении данных, мобильном доступе или паттернах. Команды: /about, /features, /import, /currency, /storage, /mobile, /patterns.",
        "about": "Qarzhy KZ — учебный финансово-бюджетный модуль по теме ERP №11. Это ограниченный учебный срез, а не полноценная ERP-система.",
        "features": "В приложении есть учёт доходов и расходов, центры затрат, месячный план-факт, ручные курсы валют, проверка и импорт CSV, экспорт CSV/XLSX и резервная копия SQLite.",
        "import": "CSV-файл разбирается в браузере на устройстве. Пользователь сопоставляет колонки, проверяет строки и подтверждает импорт. Профили Kaspi/Freedom не проверялись на реальных выписках; прямого подключения к банку нет.",
        "currency": "Базовая валюта приложения — KZT. Курсы задаются вручную; исходная сумма и курс сохраняются в новой операции. Старые операции при изменении курса не пересчитываются.",
        "storage": "Рабочие данные хранятся в локальной SQLite-базе на компьютере, где запущено приложение. Справочный бот не подключён к этой базе. Не отправляйте боту финансовые сведения; сообщения проходят через Telegram.",
        "mobile": "Интерфейс адаптируется к экрану телефона, но сервер на 127.0.0.1 доступен только на компьютере. Ссылка на хостинг ещё не настроена. Для доступа с телефона нужны выбранный HTTPS-хост и проверка доступа; после настройки APP_URL бот сможет дать ссылку, но не доступ к финансам.",
        "patterns": "В коде есть конкретные примеры Factory (создание операции), Repository (доступ к SQLite), Strategy (выбор периода сравнения), State (статус бюджета), Decorator (безопасный CSV) и Observer (обновление интерфейса).",
        "unknown": "Я отвечаю только на вопросы о Qarzhy KZ. Не отправляйте суммы, банковские выписки, данные карт, пароли или другие финансовые сведения. Напишите /help, чтобы увидеть темы.",
        "open_not_configured": "Ссылка на защищённый хостинг пока не задана.",
        "open_button": "Открыть Qarzhy KZ",
    },
    "en": {
        "start": "Hello! This is the FAQ bot for the Qarzhy KZ coursework project. It answers questions about the app but does not handle financial transactions. Do not send amounts, statements, card details, or passwords.",
        "help": "Ask about the project, features, CSV import, currencies, data storage, mobile access, or design patterns. Commands: /about, /features, /import, /currency, /storage, /mobile, /patterns.",
        "about": "Qarzhy KZ is an educational finance-and-budget module for ERP topic No. 11. It is a limited coursework project, not a complete ERP system.",
        "features": "The app includes income and expense tracking, cost centers, monthly plan-vs-actual figures, manual exchange rates, CSV validation and import, CSV/XLSX export, and SQLite backup.",
        "import": "The browser reads a CSV file on the device. The user maps columns, reviews rows, and confirms the import. Kaspi/Freedom profiles have not been tested with real statements; there is no direct bank connection.",
        "currency": "KZT is the base currency. Rates are entered manually; new transactions keep their original amount and rate. Changing a rate does not recalculate existing records.",
        "storage": "Working data is stored in a local SQLite database on the computer running the app. The FAQ bot has no connection to that database. Do not send financial details to the bot; messages pass through Telegram.",
        "mobile": "The interface adapts to phone screens, but a server at 127.0.0.1 is only available on its computer. No hosted URL is configured yet. Phone access would require an HTTPS host and access controls. Once APP_URL is configured, the bot can provide a link but cannot access financial records.",
        "patterns": "The code has concrete examples of Factory (transaction creation), Repository (SQLite access), Strategy (comparison period), State (budget status), Decorator (safe CSV), and Observer (interface refresh).",
        "unknown": "I only answer questions about Qarzhy KZ. Do not send amounts, bank statements, card details, passwords, or other financial information. Use /help to see the available topics.",
        "open_not_configured": "A secure hosted URL has not been configured yet.",
        "open_button": "Open Qarzhy KZ",
    },
    "kk": {
        "start": "Сәлеметсіз бе! Бұл Qarzhy KZ оқу жобасының анықтамалық боты. Ол қолданба туралы сұрақтарға жауап береді, бірақ қаржы операцияларын орындамайды. Сома, үзінді, карта деректері немесе құпиясөз жібермеңіз.",
        "help": "Жоба, мүмкіндіктер, CSV импорты, валюта, деректерді сақтау, телефоннан қол жеткізу немесе код үлгілері туралы сұраңыз. Командалар: /about, /features, /import, /currency, /storage, /mobile, /patterns.",
        "about": "Qarzhy KZ — ERP №11 тақырыбына арналған оқу қаржы-бюджет модулі. Бұл толық ERP жүйесі емес, оқу жобасының шектеулі бөлігі.",
        "features": "Қолданбада кіріс пен шығыс есебі, шығын орталықтары, айлық жоспар-факт, қолмен енгізілетін бағамдар, CSV тексеру және импорт, CSV/XLSX экспорты мен SQLite сақтық көшірмесі бар.",
        "import": "CSV файлын құрылғыдағы браузер оқиды. Пайдаланушы бағандарды сәйкестендіріп, жолдарды тексеріп, импортты растайды. Kaspi/Freedom профильдері нақты үзінділермен тексерілмеген; банкке тікелей қосылу жоқ.",
        "currency": "Негізгі валюта — KZT. Бағамдар қолмен енгізіледі; жаңа операцияда бастапқы сома мен бағам сақталады. Бағам өзгерсе, бұрынғы жазбалар қайта есептелмейді.",
        "storage": "Жұмыс деректері қолданба іске қосылған компьютердегі SQLite дерекқорында сақталады. Анықтамалық бот бұл дерекқорға қосылмаған. Ботқа қаржы мәліметтерін жібермеңіз; хабарламалар Telegram арқылы өтеді.",
        "mobile": "Интерфейс телефон экранына бейімделеді, бірақ 127.0.0.1 сервері тек өзі іске қосылған компьютерде ашылады. Хостинг сілтемесі әлі бапталмаған. Телефоннан қол жеткізу үшін HTTPS-хост пен қолжетімділікті тексеру керек; APP_URL бапталған соң бот сілтеме береді, бірақ қаржы жазбаларына кірмейді.",
        "patterns": "Кодта Factory (операцияны жасау), Repository (SQLite-ке қол жеткізу), Strategy (салыстыру кезеңі), State (бюджет күйі), Decorator (CSV қорғау) және Observer (интерфейсті жаңарту) үлгілері бар.",
        "unknown": "Мен тек Qarzhy KZ туралы сұрақтарға жауап беремін. Сома, банк үзіндісі, карта деректері, құпиясөз немесе басқа қаржы мәліметтерін жібермеңіз. Тақырыптарды көру үшін /help жазыңыз.",
        "open_not_configured": "Қорғалған хостинг сілтемесі әлі бапталмаған.",
        "open_button": "Qarzhy KZ ашу",
    },
}

_COMMANDS = {
    "/about": "about",
    "/features": "features",
    "/import": "import",
    "/currency": "currency",
    "/storage": "storage",
    "/mobile": "mobile",
    "/patterns": "patterns",
}


def validate_app_url(value: str) -> str:
    url = value.strip()
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ValueError("APP_URL must be an HTTPS URL without embedded credentials or a fragment.")
    return url.rstrip("/")


def _language(update: dict[str, Any]) -> str:
    message = update.get("message", {})
    user = message.get("from", {}) if isinstance(message, dict) else {}
    code = user.get("language_code", "ru") if isinstance(user, dict) else "ru"
    if not isinstance(code, str):
        return "ru"
    return next((language for language in ("ru", "en", "kk") if code.lower().startswith(language)), "ru")


def build_reply(update: object, app_url: str | None = None) -> dict[str, Any] | None:
    if not isinstance(update, dict):
        return None
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    incoming = message.get("text")
    if not isinstance(chat, dict) or not isinstance(chat.get("id"), int):
        return None
    if not isinstance(incoming, str):
        return None

    language = _language(update)
    answers = _FAQ[language]
    parts = incoming.strip().split(maxsplit=1)
    command = parts[0].split("@", 1)[0].lower() if parts else ""
    if command == "/start":
        answer = answers["start"]
        reply_markup = None
        if app_url:
            answer += "\n\n"
            reply_markup = {
                "inline_keyboard": [[
                    {"text": answers["open_button"], "url": validate_app_url(app_url)}
                ]]
            }
        else:
            answer += f"\n\n{answers['open_not_configured']}"
        result = {"chat_id": chat["id"], "text": answer}
        if reply_markup is not None:
            result["reply_markup"] = reply_markup
        return result

    if command == "/help":
        topic = "help"
    else:
        topic = _COMMANDS.get(command)
        if topic is None:
            normalized = incoming.casefold()
            keys = (
                (("erp", "project", "purpose", "проект", "назначение", "about", "жоба"), "about"),
                (("возмож", "функц", "features", "мүмкін"), "features"),
                (("csv", "импорт", "выписк", "import", "үзінді"), "import"),
                (("валют", "курс", "currency", "rate", "бағам"), "currency"),
                (("хран", "баз", "local", "storage", "сақтал"), "storage"),
                (("телефон", "мобиль", "pwa", "mobile", "телеграм", "telegram"), "mobile"),
                (("паттерн", "factory", "repository", "strategy", "үлгі"), "patterns"),
            )
            topic = next(
                (answer_key for words, answer_key in keys if any(word in normalized for word in words)),
                "unknown",
            )
    return {"chat_id": chat["id"], "text": answers[topic]}


def telegram_request(token: str, method: str, payload: dict[str, Any]) -> Any:
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=40) as response:
            result = json.loads(response.read())
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        raise RuntimeError("Telegram API request failed.") from None
    if not isinstance(result, dict) or not result.get("ok"):
        raise RuntimeError("Telegram API returned an unsuccessful response.")
    return result.get("result")


def run_bot(
    token: str,
    app_url: str,
    api_call: Callable[[str, dict[str, Any]], Any] | None = None,
    stop_after: int | None = None,
) -> None:
    if not token.strip():
        raise ValueError("BOT_TOKEN is required.")
    safe_app_url = validate_app_url(app_url)
    call = api_call or (lambda method, payload: telegram_request(token, method, payload))
    offset = 0
    processed = 0
    while stop_after is None or processed < stop_after:
        updates = call(
            "getUpdates",
            {"offset": offset, "timeout": 25, "allowed_updates": ["message"]},
        )
        if not isinstance(updates, list):
            raise RuntimeError("Telegram returned an invalid update list.")
        for update in updates:
            if not isinstance(update, dict):
                continue
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                offset = max(offset, update_id + 1)
            reply = build_reply(update, safe_app_url)
            if reply:
                call("sendMessage", reply)
            processed += 1
            if stop_after is not None and processed >= stop_after:
                return


def main() -> None:
    token = os.environ.get("BOT_TOKEN", "")
    app_url = os.environ.get("APP_URL", "")
    if not token or not app_url:
        raise SystemExit(
            "Set BOT_TOKEN and APP_URL after choosing a secure HTTPS host. "
            "No Telegram account or hosted URL is configured by this project."
        )
    run_bot(token, app_url)


if __name__ == "__main__":
    main()
