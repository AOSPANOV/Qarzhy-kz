from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class InputError(ValueError):
    """Отображаемая ошибка проверки пользовательских данных."""


CURRENCY_MINOR_UNITS = {
    "KZT": 2,
    "USD": 2,
    "EUR": 2,
    "RUB": 2,
    "GBP": 2,
    "CNY": 2,
    "JPY": 0,
    "CHF": 2,
    "CAD": 2,
    "AUD": 2,
    "AED": 2,
    "TRY": 2,
}


def parse_tenge(raw: object) -> int:
    if not isinstance(raw, (str, int, float, Decimal)):
        raise InputError("Введите сумму в тенге.")
    try:
        value = Decimal(str(raw).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise InputError("Сумма должна быть числом.") from None
    if not value.is_finite() or value <= 0:
        raise InputError("Сумма должна быть больше нуля.")
    if value > Decimal("1000000000000"):
        raise InputError("Сумма слишком велика.")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_currency_minor(raw: object, currency: object) -> int:
    if not isinstance(currency, str):
        raise InputError("Выберите поддерживаемую валюту.")
    code = currency.strip().upper()
    if code not in CURRENCY_MINOR_UNITS:
        raise InputError("Выберите поддерживаемую валюту.")
    if not isinstance(raw, (str, int, float, Decimal)):
        raise InputError("Введите сумму.")

    text = str(raw).strip()
    for marker in (
        "₸",
        "$",
        "€",
        "£",
        "¥",
        "₽",
        "KZT",
        "USD",
        "EUR",
        "RUB",
        "GBP",
        "CNY",
        "JPY",
        "CHF",
        "CAD",
        "AUD",
        "AED",
        "TRY",
    ):
        text = text.replace(marker, "").replace(marker.lower(), "")
    text = text.replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        groups = text.split(",")
        if len(groups) > 1 and all(len(group) == 3 for group in groups[1:]):
            text = "".join(groups)
        elif len(groups) == 2:
            text = text.replace(",", ".")
        else:
            raise InputError("Сумма должна быть числом.")
    else:
        text = text.replace(",", ".")
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        raise InputError("Сумма должна быть числом.") from None
    if not value.is_finite() or value <= 0:
        raise InputError("Сумма должна быть больше нуля.")
    if value > Decimal("1000000000000"):
        raise InputError("Сумма слишком велика.")
    scale = Decimal(10) ** CURRENCY_MINOR_UNITS[code]
    return int((value * scale).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_exchange_rate(raw: object) -> str:
    if not isinstance(raw, (str, int, float, Decimal)):
        raise InputError("Укажите курс обмена в тенге.")
    try:
        value = Decimal(str(raw).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise InputError("Курс обмена должен быть числом.") from None
    if not value.is_finite() or value <= 0:
        raise InputError("Курс обмена должен быть больше нуля.")
    value = value.normalize()
    if value > Decimal("1000000000") or value.as_tuple().exponent < -10:
        raise InputError("Курс обмена слишком велик или содержит лишние знаки.")
    return format(value, "f")


def convert_to_tenge(
    amount_minor: int,
    currency: str,
    kzt_per_unit: object,
) -> int:
    if currency not in CURRENCY_MINOR_UNITS:
        raise InputError("Выберите поддерживаемую валюту.")
    if currency == "KZT":
        return amount_minor
    rate = Decimal(parse_exchange_rate(kzt_per_unit))
    amount = Decimal(amount_minor) / (Decimal(10) ** CURRENCY_MINOR_UNITS[currency])
    return parse_tenge(amount * rate)


def format_tenge(tiyn: int) -> str:
    value = Decimal(tiyn) / 100
    formatted = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    if formatted.endswith(",00"):
        formatted = formatted[:-3]
    return f"{formatted} ₸"
