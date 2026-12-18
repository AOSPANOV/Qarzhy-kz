from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from qarzhy.money import (
    CURRENCY_MINOR_UNITS,
    InputError,
    convert_to_tenge,
    parse_currency_minor,
    parse_exchange_rate,
)

CATEGORIES = {
    "Еда",
    "Транспорт",
    "Жильё",
    "Здоровье",
    "Образование",
    "Покупки",
    "Развлечения",
    "Связь",
    "Зарплата",
    "Другое",
}
INCOME_CATEGORIES = {"Зарплата", "Другое"}
EXPENSE_CATEGORIES = CATEGORIES - INCOME_CATEGORIES
DEFAULT_COST_CENTERS = (
    "Общие",
    "Администрация",
    "Продажи",
    "Операции",
)


@dataclass(frozen=True)
class Transaction:
    kind: str
    amount_tiyn: int
    original_amount_minor: int
    original_currency: str
    fx_rate: str
    category: str
    description: str
    occurred_on: str
    cost_center_id: int | None = None


class TransactionFactory:
    """Creates only validated transaction values for the persistence layer."""

    def create(self, payload: object) -> Transaction:
        if not isinstance(payload, dict):
            raise InputError("Некорректные данные операции.")

        kind = payload.get("kind")
        if not isinstance(kind, str) or kind not in {"income", "expense"}:
            raise InputError("Выберите доход или расход.")

        category = payload.get("category")
        if not isinstance(category, str) or category not in CATEGORIES:
            raise InputError("Выберите категорию из списка.")
        if kind == "income" and category not in INCOME_CATEGORIES:
            raise InputError("Для дохода выберите категорию «Зарплата» или «Другое».")
        if kind == "expense" and category not in EXPENSE_CATEGORIES:
            raise InputError("Для расхода выберите категорию из списка расходов.")

        description = payload.get("description", "")
        if not isinstance(description, str) or len(description.strip()) > 120:
            raise InputError("Комментарий должен содержать не более 120 символов.")

        occurred_on = payload.get("occurred_on")
        if not isinstance(occurred_on, str):
            raise InputError("Укажите дату операции.")
        try:
            parsed_date = date.fromisoformat(occurred_on)
        except ValueError:
            raise InputError("Укажите корректную дату операции.") from None
        if parsed_date.isoformat() != occurred_on:
            raise InputError("Укажите корректную дату операции.")
        if parsed_date > date.today():
            raise InputError("Дата операции не может быть в будущем.")

        cost_center_id = payload.get("cost_center_id")
        if cost_center_id is not None and (
            isinstance(cost_center_id, bool)
            or not isinstance(cost_center_id, int)
            or cost_center_id <= 0
        ):
            raise InputError("Выберите центр затрат.")

        currency = payload.get("currency", "KZT")
        if not isinstance(currency, str):
            raise InputError("Выберите поддерживаемую валюту.")
        currency = currency.strip().upper()
        if currency not in CURRENCY_MINOR_UNITS:
            raise InputError("Выберите поддерживаемую валюту.")
        original_amount_minor = parse_currency_minor(payload.get("amount"), currency)
        fx_rate = (
            "1"
            if currency == "KZT"
            else parse_exchange_rate(payload.get("fx_rate"))
        )

        return Transaction(
            kind=kind,
            amount_tiyn=convert_to_tenge(
                original_amount_minor,
                currency,
                fx_rate,
            ),
            original_amount_minor=original_amount_minor,
            original_currency=currency,
            fx_rate=fx_rate,
            category=category,
            description=description.strip(),
            occurred_on=occurred_on,
            cost_center_id=cost_center_id,
        )


def validate_month(raw: str) -> str:
    try:
        parsed = date.fromisoformat(f"{raw}-01")
    except (TypeError, ValueError):
        raise InputError("Выберите месяц в формате ГГГГ-ММ.") from None
    if parsed.strftime("%Y-%m") != raw:
        raise InputError("Выберите месяц в формате ГГГГ-ММ.")
    return raw
