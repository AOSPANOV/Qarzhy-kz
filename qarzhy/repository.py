from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import date, datetime
from typing import Any, Protocol

from qarzhy.domain import (
    CATEGORIES,
    DEFAULT_COST_CENTERS,
    EXPENSE_CATEGORIES,
    TransactionFactory,
    validate_month,
)
from qarzhy.money import (
    CURRENCY_MINOR_UNITS,
    InputError,
    parse_exchange_rate,
    parse_tenge,
)
from qarzhy.patterns import (
    AnalyticsStrategy,
    BudgetLimit,
    PreviousCalendarMonthStrategy,
    month_bounds,
)


class FinanceRepository(Protocol):
    def add_transaction(self, payload: object) -> int: ...

    def update_transaction(self, transaction_id: int, payload: object) -> bool: ...

    def set_budget(
        self,
        month: str,
        category: object,
        raw_amount: object,
        cost_center_id: object = None,
    ) -> None: ...

    def copy_budget_plans_from_month(
        self,
        source_month: str,
        target_month: str,
    ) -> dict[str, int]: ...

    def cost_centers(self) -> list[dict[str, Any]]: ...

    def exchange_rates(self) -> list[dict[str, Any]]: ...

    def operation_templates(self) -> list[dict[str, Any]]: ...

    def save_operation_template(self, name: object, payload: object) -> int: ...

    def delete_operation_template(self, template_id: int) -> bool: ...

    def set_exchange_rate(self, currency: object, raw_rate: object) -> None: ...

    def dashboard(
        self,
        month: str,
        strategy: AnalyticsStrategy | None = None,
        page: int = 1,
        page_size: int = 50,
        search: str = "",
        kind: str | None = None,
        category: str | None = None,
        cost_center_id: int | None = None,
    ) -> dict[str, Any]: ...

    def transactions_for_month(self, month: str) -> list[dict[str, Any]]: ...

    def preview_import(self, records: object) -> dict[str, Any]: ...

    def import_transactions(self, records: object) -> dict[str, Any]: ...

    def delete_transaction(self, transaction_id: int) -> bool: ...


class SQLiteRepository:
    """Repository boundary for all application queries and writes."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        transaction_factory: TransactionFactory | None = None,
    ) -> None:
        self._connection = connection
        self._transaction_factory = transaction_factory or TransactionFactory()

    def add_transaction(self, payload: object) -> int:
        transaction = self._transaction_factory.create(payload)
        cost_center_id = self._resolve_cost_center(transaction.cost_center_id)
        cursor = self._connection.execute(
            """
            INSERT INTO transactions
                (kind, amount_tiyn, category, description, occurred_on, cost_center_id,
                 original_amount_minor, original_currency, fx_rate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction.kind,
                transaction.amount_tiyn,
                transaction.category,
                transaction.description,
                transaction.occurred_on,
                cost_center_id,
                transaction.original_amount_minor,
                transaction.original_currency,
                transaction.fx_rate,
            ),
        )
        self._connection.commit()
        return int(cursor.lastrowid)

    def update_transaction(self, transaction_id: int, payload: object) -> bool:
        transaction = self._transaction_factory.create(payload)
        cost_center_id = (
            self._resolve_cost_center(transaction.cost_center_id)
            if transaction.cost_center_id is not None
            else None
        )
        cursor = self._connection.execute(
            """
            UPDATE transactions
            SET kind = ?, amount_tiyn = ?, category = ?, description = ?, occurred_on = ?,
                cost_center_id = COALESCE(?, cost_center_id),
                original_amount_minor = ?, original_currency = ?, fx_rate = ?
            WHERE id = ?
            """,
            (
                transaction.kind,
                transaction.amount_tiyn,
                transaction.category,
                transaction.description,
                transaction.occurred_on,
                cost_center_id,
                transaction.original_amount_minor,
                transaction.original_currency,
                transaction.fx_rate,
                transaction_id,
            ),
        )
        self._connection.commit()
        return cursor.rowcount == 1

    def set_budget(
        self,
        month: str,
        category: object,
        raw_amount: object,
        cost_center_id: object = None,
    ) -> None:
        validate_month(month)
        if not isinstance(category, str) or category not in EXPENSE_CATEGORIES:
            raise InputError("Выберите категорию расходов.")
        amount = parse_tenge(raw_amount)
        center_id = self._resolve_cost_center(cost_center_id)
        self._connection.execute(
            """
            INSERT INTO budget_plans(month, category, cost_center_id, amount_tiyn)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(month, category, cost_center_id)
            DO UPDATE SET amount_tiyn = excluded.amount_tiyn
            """,
            (month, category, center_id, amount),
        )
        self._connection.commit()

    def copy_budget_plans_from_month(
        self,
        source_month: str,
        target_month: str,
    ) -> dict[str, int]:
        validate_month(source_month)
        validate_month(target_month)
        if source_month == target_month:
            raise InputError("Периоды источника и назначения должны различаться.")

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            source_count = self._connection.execute(
                "SELECT COUNT(*) FROM budget_plans WHERE month = ?",
                (source_month,),
            ).fetchone()[0]
            cursor = self._connection.execute(
                """
                INSERT INTO budget_plans(month, category, cost_center_id, amount_tiyn)
                SELECT ?, category, cost_center_id, amount_tiyn
                FROM budget_plans
                WHERE month = ?
                ON CONFLICT(month, category, cost_center_id) DO NOTHING
                """,
                (target_month, source_month),
            )
            copied = max(cursor.rowcount, 0)
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise

        return {
            "copied": copied,
            "skipped": source_count - copied,
        }

    def cost_centers(self) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            "SELECT id, name FROM cost_centers ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]

    def exchange_rates(self) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            """
            SELECT currency, kzt_per_unit, updated_at
            FROM exchange_rates
            ORDER BY CASE currency WHEN 'KZT' THEN 0 ELSE 1 END, currency
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def operation_templates(self) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            """
            SELECT template.id, template.name, template.kind, template.category,
                   template.original_amount_minor, template.original_currency,
                   template.fx_rate, template.cost_center_id,
                   centers.name AS cost_center, template.description
            FROM operation_templates AS template
            JOIN cost_centers AS centers ON centers.id = template.cost_center_id
            ORDER BY template.name COLLATE NOCASE, template.id
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def save_operation_template(self, name: object, payload: object) -> int:
        if not isinstance(name, str) or not name.strip():
            raise InputError("Введите название шаблона.")
        name = name.strip()
        if len(name) > 60:
            raise InputError("Название шаблона не должно быть длиннее 60 символов.")
        if not isinstance(payload, dict):
            raise InputError("Некорректные данные операции.")
        normalized_name = name.casefold()
        if any(
            row["name"].casefold() == normalized_name
            for row in self.operation_templates()
        ):
            raise InputError("Шаблон с таким названием уже есть.")

        transaction_payload = dict(payload)
        transaction_payload["occurred_on"] = date.today().isoformat()
        transaction = self._transaction_factory.create(transaction_payload)
        cost_center_id = self._resolve_cost_center(transaction.cost_center_id)
        try:
            cursor = self._connection.execute(
                """
                INSERT INTO operation_templates
                    (name, kind, category, original_amount_minor, original_currency,
                     fx_rate, cost_center_id, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    transaction.kind,
                    transaction.category,
                    transaction.original_amount_minor,
                    transaction.original_currency,
                    transaction.fx_rate,
                    cost_center_id,
                    transaction.description,
                ),
            )
            self._connection.commit()
        except sqlite3.IntegrityError as error:
            self._connection.rollback()
            if "operation_templates" in str(error):
                raise InputError("Шаблон с таким названием уже есть.") from None
            raise
        return int(cursor.lastrowid)

    def delete_operation_template(self, template_id: int) -> bool:
        cursor = self._connection.execute(
            "DELETE FROM operation_templates WHERE id = ?",
            (template_id,),
        )
        self._connection.commit()
        return cursor.rowcount == 1

    def set_exchange_rate(self, currency: object, raw_rate: object) -> None:
        if not isinstance(currency, str):
            raise InputError("Выберите поддерживаемую валюту.")
        code = currency.strip().upper()
        if code not in CURRENCY_MINOR_UNITS:
            raise InputError("Выберите поддерживаемую валюту.")
        rate = parse_exchange_rate(raw_rate)
        if code == "KZT" and rate != "1":
            raise InputError("Базовый курс KZT всегда равен 1.")
        self._connection.execute(
            """
            INSERT INTO exchange_rates(currency, kzt_per_unit, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(currency) DO UPDATE SET
                kzt_per_unit = excluded.kzt_per_unit,
                updated_at = CURRENT_TIMESTAMP
            """,
            (code, rate),
        )
        self._connection.commit()

    def _rate_for(self, currency: str) -> str:
        row = self._connection.execute(
            "SELECT kzt_per_unit FROM exchange_rates WHERE currency = ?",
            (currency,),
        ).fetchone()
        if row is None:
            raise InputError("Сначала задайте курс валюты к KZT в настройках.")
        return str(row["kzt_per_unit"])

    def _resolve_cost_center(self, raw_id: object) -> int:
        if raw_id is None:
            row = self._connection.execute(
                "SELECT id FROM cost_centers WHERE name = ?",
                (DEFAULT_COST_CENTERS[0],),
            ).fetchone()
            return int(row["id"])
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id <= 0:
            raise InputError("Выберите центр затрат.")
        row = self._connection.execute(
            "SELECT id FROM cost_centers WHERE id = ?",
            (raw_id,),
        ).fetchone()
        if row is None:
            raise InputError("Выберите центр затрат.")
        return int(row["id"])

    def dashboard(
        self,
        month: str,
        strategy: AnalyticsStrategy | None = None,
        page: int = 1,
        page_size: int = 50,
        search: str = "",
        kind: str | None = None,
        category: str | None = None,
        cost_center_id: int | None = None,
    ) -> dict[str, Any]:
        validate_month(month)
        current_start, current_end = month_bounds(month)
        comparison_strategy = strategy or PreviousCalendarMonthStrategy()
        previous_month = comparison_strategy.comparison_month(month)

        totals = self._connection.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN kind = 'income' THEN amount_tiyn ELSE 0 END), 0) AS income,
                COALESCE(SUM(CASE WHEN kind = 'expense' THEN amount_tiyn ELSE 0 END), 0) AS expense
            FROM transactions WHERE occurred_on >= ? AND occurred_on < ?
            """,
            (current_start, current_end),
        ).fetchone()

        previous_income = 0
        previous_expense = 0
        if previous_month is not None:
            previous_start, previous_end = month_bounds(previous_month)
            previous_totals = self._connection.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN kind = 'income' THEN amount_tiyn ELSE 0 END), 0) AS income,
                    COALESCE(SUM(CASE WHEN kind = 'expense' THEN amount_tiyn ELSE 0 END), 0) AS expense
                FROM transactions WHERE occurred_on >= ? AND occurred_on < ?
                """,
                (previous_start, previous_end),
            ).fetchone()
            previous_income = previous_totals["income"]
            previous_expense = previous_totals["expense"]

        categories = self._connection.execute(
            """
            SELECT category, SUM(amount_tiyn) AS spent
            FROM transactions
            WHERE kind = 'expense' AND occurred_on >= ? AND occurred_on < ?
            GROUP BY category ORDER BY spent DESC, category
            """,
            (current_start, current_end),
        ).fetchall()
        daily_flow = self._connection.execute(
            """
            SELECT occurred_on AS date,
                   COALESCE(SUM(CASE WHEN kind = 'income' THEN amount_tiyn ELSE 0 END), 0) AS income,
                   COALESCE(SUM(CASE WHEN kind = 'expense' THEN amount_tiyn ELSE 0 END), 0) AS expense
            FROM transactions
            WHERE occurred_on >= ? AND occurred_on < ?
            GROUP BY occurred_on
            ORDER BY occurred_on
            """,
            (current_start, current_end),
        ).fetchall()
        budget_rows = self._connection.execute(
            """
            SELECT p.category, p.amount_tiyn, p.cost_center_id
            FROM budget_plans AS p
            JOIN cost_centers AS c ON c.id = p.cost_center_id
            WHERE p.month = ?
            ORDER BY c.name, p.category
            """,
            (month,),
        ).fetchall()
        transaction_page = self.transactions_page(
            month,
            page,
            page_size,
            search,
            kind,
            category,
            cost_center_id,
        )
        total_transaction_count = self._connection.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]

        actual_rows = self._connection.execute(
            """
            SELECT category, cost_center_id, SUM(amount_tiyn) AS spent
            FROM transactions
            WHERE kind = 'expense' AND occurred_on >= ? AND occurred_on < ?
            GROUP BY category, cost_center_id
            """,
            (current_start, current_end),
        ).fetchall()
        planned_by_key = {
            (row["category"], row["cost_center_id"]): row for row in budget_rows
        }
        actual_by_key = {
            (row["category"], row["cost_center_id"]): row["spent"]
            for row in actual_rows
        }
        centers = self.cost_centers()
        centers_by_id = {center["id"]: center["name"] for center in centers}
        plan_fact = []
        budgets = []
        keys = set(planned_by_key) | set(actual_by_key)
        for category, center_id in sorted(
            keys, key=lambda key: (centers_by_id[key[1]], key[0])
        ):
            plan_row = planned_by_key.get((category, center_id))
            spent = actual_by_key.get((category, center_id), 0)
            if plan_row is not None:
                planned = int(plan_row["amount_tiyn"])
                status = BudgetLimit.evaluate(spent, planned).as_dict(category)
                entry = {
                    **status,
                    "cost_center_id": center_id,
                    "cost_center": centers_by_id[center_id],
                    "plan": planned,
                    "fact": spent,
                    "remaining": max(planned - spent, 0),
                    "overrun": max(spent - planned, 0),
                    "variance": spent - planned,
                    "has_plan": True,
                }
                budgets.append(entry)
            else:
                entry = {
                    "category": category,
                    "cost_center_id": center_id,
                    "cost_center": centers_by_id[center_id],
                    "plan": None,
                    "fact": spent,
                    "remaining": None,
                    "overrun": None,
                    "variance": None,
                    "status": "not_planned",
                    "progress": 0,
                    "has_plan": False,
                }
            plan_fact.append(entry)

        center_summary = []
        for center in centers:
            center_rows = [
                row for row in plan_fact if row["cost_center_id"] == center["id"]
            ]
            planned_total = sum(
                row["plan"] for row in center_rows if row["has_plan"]
            )
            fact_total = sum(row["fact"] for row in center_rows)
            center_summary.append(
                {
                    "cost_center_id": center["id"],
                    "cost_center": center["name"],
                    "plan": planned_total,
                    "fact": fact_total,
                    "remaining": max(planned_total - fact_total, 0),
                    "overrun": max(fact_total - planned_total, 0),
                    "variance": fact_total - planned_total,
                }
            )
        return {
            "month": month,
            "income": totals["income"],
            "expense": totals["expense"],
            "balance": totals["income"] - totals["expense"],
            "previous_month": previous_month,
            "previous_income": previous_income,
            "previous_expense": previous_expense,
            "total_transaction_count": total_transaction_count,
            "categories": [dict(row) for row in categories],
            "daily_flow": [dict(row) for row in daily_flow],
            "budgets": budgets,
            "plan_fact": plan_fact,
            "cost_centers": centers,
            "cost_center_summary": center_summary,
            "exchange_rates": self.exchange_rates(),
            "transactions": transaction_page["transactions"],
            "transaction_page": {
                key: value
                for key, value in transaction_page.items()
                if key != "transactions"
            },
        }

    def transactions_page(
        self,
        month: str,
        page: int = 1,
        page_size: int = 50,
        search: str = "",
        kind: str | None = None,
        category: str | None = None,
        cost_center_id: int | None = None,
    ) -> dict[str, Any]:
        validate_month(month)
        if isinstance(page, bool) or not isinstance(page, int) or page < 1:
            raise InputError("Номер страницы должен быть положительным числом.")
        if (
            isinstance(page_size, bool)
            or not isinstance(page_size, int)
            or not 1 <= page_size <= 100
        ):
            raise InputError("Размер страницы должен быть от 1 до 100.")
        if not isinstance(search, str) or len(search) > 100:
            raise InputError("Поисковый запрос слишком длинный.")
        if kind == "":
            kind = None
        if kind is not None and kind not in {"income", "expense"}:
            raise InputError("Выберите доход или расход.")
        if category == "":
            category = None
        if category is not None and category not in CATEGORIES:
            raise InputError("Выберите категорию из списка.")
        if cost_center_id is not None:
            cost_center_id = self._resolve_cost_center(cost_center_id)

        start, end = month_bounds(month)
        conditions = ["t.occurred_on >= ?", "t.occurred_on < ?"]
        values: list[object] = [start, end]
        if kind is not None:
            conditions.append("t.kind = ?")
            values.append(kind)
        if category is not None:
            conditions.append("t.category = ?")
            values.append(category)
        if cost_center_id is not None:
            conditions.append("t.cost_center_id = ?")
            values.append(cost_center_id)
        if search.strip():
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            conditions.append(
                "(qarzhy_casefold(t.description) LIKE qarzhy_casefold(?) ESCAPE '\\' "
                "OR qarzhy_casefold(t.category) LIKE qarzhy_casefold(?) ESCAPE '\\' "
                "OR qarzhy_casefold(c.name) LIKE qarzhy_casefold(?) ESCAPE '\\')"
            )
            pattern = f"%{escaped}%"
            values.extend((pattern, pattern, pattern))
        where = " AND ".join(conditions)
        total = int(
            self._connection.execute(
                f"""
                SELECT COUNT(*)
                FROM transactions AS t
                JOIN cost_centers AS c ON c.id = t.cost_center_id
                WHERE {where}
                """,
                values,
            ).fetchone()[0]
        )
        pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, pages)
        rows = self._connection.execute(
            f"""
            SELECT t.id, t.kind, t.amount_tiyn, t.original_amount_minor,
                   t.original_currency, t.fx_rate, t.category, t.description,
                   t.occurred_on, t.cost_center_id, c.name AS cost_center
            FROM transactions AS t
            JOIN cost_centers AS c ON c.id = t.cost_center_id
            WHERE {where}
            ORDER BY t.occurred_on DESC, t.id DESC
            LIMIT ? OFFSET ?
            """,
            (*values, page_size, (page - 1) * page_size),
        ).fetchall()
        return {
            "transactions": [dict(row) for row in rows],
            "page": page,
            "page_size": page_size,
            "pages": pages,
            "total": total,
        }

    def transactions_for_month(self, month: str) -> list[dict[str, Any]]:
        validate_month(month)
        start, end = month_bounds(month)
        rows = self._connection.execute(
            """
            SELECT t.kind, t.amount_tiyn, t.original_amount_minor,
                   t.original_currency, t.fx_rate, t.category, t.description,
                   t.occurred_on, t.cost_center_id, c.name AS cost_center
            FROM transactions AS t
            JOIN cost_centers AS c ON c.id = t.cost_center_id
            WHERE t.occurred_on >= ? AND t.occurred_on < ?
            ORDER BY t.occurred_on DESC, t.id DESC
            """,
            (start, end),
        ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _normalize_import_date(raw: object) -> str:
        if not isinstance(raw, str) or not raw.strip():
            raise InputError("В строке импорта отсутствует дата.")
        value = raw.strip()
        try:
            return date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            pass
        for date_format in (
            "%d.%m.%Y",
            "%d/%m/%Y",
            "%d-%m-%Y",
            "%m/%d/%Y",
            "%Y/%m/%d",
            "%Y-%m-%d %H:%M:%S",
            "%d.%m.%Y %H:%M:%S",
        ):
            try:
                return datetime.strptime(value, date_format).date().isoformat()
            except ValueError:
                continue
        raise InputError("Укажите дату в распознаваемом формате.")

    def _prepare_import_record(self, record: object) -> dict[str, Any]:
        if not isinstance(record, dict):
            raise InputError("Строка импорта имеет неверный формат.")
        kind = record.get("kind")
        currency = record.get("currency", "KZT")
        category = record.get("category") or "Другое"
        description = record.get("description", "")
        if not isinstance(description, str):
            raise InputError("Описание операции должно быть текстом.")
        reference = record.get("external_reference", "")
        if not isinstance(reference, str) or len(reference) > 200:
            raise InputError("Номер операции должен содержать не более 200 символов.")
        occurred_on = self._normalize_import_date(record.get("occurred_on"))
        if not isinstance(currency, str):
            raise InputError("Выберите поддерживаемую валюту.")
        currency = currency.strip().upper()
        raw_rate = record.get("fx_rate")
        if currency != "KZT" and (raw_rate is None or raw_rate == ""):
            raw_rate = self._rate_for(currency)
        payload = {
            "kind": kind,
            "amount": record.get("amount"),
            "currency": currency,
            "fx_rate": raw_rate,
            "category": category,
            "description": description,
            "occurred_on": occurred_on,
            "cost_center_id": record.get("cost_center_id"),
        }
        transaction = self._transaction_factory.create(payload)
        center_id = self._resolve_cost_center(transaction.cost_center_id)
        identity = (
            [
                reference,
                occurred_on,
                transaction.kind,
                transaction.original_currency,
                transaction.original_amount_minor,
            ]
            if reference
            else [
                occurred_on,
                transaction.kind,
                transaction.original_currency,
                transaction.original_amount_minor,
                transaction.category,
                center_id,
                transaction.description.strip().casefold(),
            ]
        )
        fingerprint = hashlib.sha256(
            json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            )
        ).hexdigest()
        return {
            "transaction": transaction,
            "cost_center_id": center_id,
            "fingerprint": fingerprint,
            "external_reference": reference,
        }

    def preview_import(self, records: object) -> dict[str, Any]:
        if not isinstance(records, list) or not records:
            raise InputError("Выберите CSV со строками операций.")
        if len(records) > 500:
            raise InputError("За один раз можно проверить не более 500 строк.")
        seen: set[str] = set()
        results = []
        valid_count = 0
        duplicate_count = 0
        error_count = 0
        for index, record in enumerate(records, start=1):
            try:
                candidate = self._prepare_import_record(record)
                fingerprint = candidate["fingerprint"]
                exists = self._connection.execute(
                    "SELECT 1 FROM import_fingerprints WHERE fingerprint = ?",
                    (fingerprint,),
                ).fetchone()
                duplicate = bool(exists) or fingerprint in seen
                seen.add(fingerprint)
                transaction = candidate["transaction"]
                result = {
                    "row": index,
                    "valid": True,
                    "duplicate": duplicate,
                    "errors": [],
                    "occurred_on": transaction.occurred_on,
                    "kind": transaction.kind,
                    "amount_tiyn": transaction.amount_tiyn,
                    "original_amount_minor": transaction.original_amount_minor,
                    "original_currency": transaction.original_currency,
                    "category": transaction.category,
                    "description": transaction.description,
                    "cost_center_id": candidate["cost_center_id"],
                }
                valid_count += 1
                duplicate_count += int(duplicate)
                results.append(result)
            except InputError as error:
                error_count += 1
                results.append(
                    {
                        "row": index,
                        "valid": False,
                        "duplicate": False,
                        "errors": [str(error)],
                    }
                )
        return {
            "rows": results,
            "valid": valid_count,
            "duplicates": duplicate_count,
            "errors": error_count,
        }

    def import_transactions(self, records: object) -> dict[str, Any]:
        if not isinstance(records, list) or not records:
            raise InputError("Выберите строки для импорта.")
        if len(records) > 500:
            raise InputError("За один раз можно импортировать не более 500 строк.")
        imported = 0
        duplicates = []
        errors = []
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            for index, record in enumerate(records, start=1):
                try:
                    candidate = self._prepare_import_record(record)
                except InputError as error:
                    errors.append({"row": index, "errors": [str(error)]})
                    continue
                force_duplicate = (
                    record.get("force_duplicate", False)
                    if isinstance(record, dict)
                    else False
                )
                if not isinstance(force_duplicate, bool):
                    errors.append(
                        {
                            "row": index,
                            "errors": ["Некорректный выбор повтора операции."],
                        }
                    )
                    continue
                fingerprint = candidate["fingerprint"]
                exists = self._connection.execute(
                    "SELECT 1 FROM import_fingerprints WHERE fingerprint = ?",
                    (fingerprint,),
                ).fetchone()
                if exists and not force_duplicate:
                    duplicates.append(index)
                    continue
                transaction = candidate["transaction"]
                cursor = self._connection.execute(
                    """
                    INSERT INTO transactions
                        (kind, amount_tiyn, category, description, occurred_on,
                         cost_center_id, original_amount_minor, original_currency, fx_rate)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        transaction.kind,
                        transaction.amount_tiyn,
                        transaction.category,
                        transaction.description,
                        transaction.occurred_on,
                        candidate["cost_center_id"],
                        transaction.original_amount_minor,
                        transaction.original_currency,
                        transaction.fx_rate,
                    ),
                )
                stored_fingerprint = (
                    hashlib.sha256(
                        f"{fingerprint}:{uuid.uuid4().hex}".encode("utf-8")
                    ).hexdigest()
                    if exists
                    else fingerprint
                )
                self._connection.execute(
                    """
                    INSERT INTO import_fingerprints(fingerprint, transaction_id)
                    VALUES (?, ?)
                    """,
                    (stored_fingerprint, int(cursor.lastrowid)),
                )
                imported += 1
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        return {
            "imported": imported,
            "duplicates": duplicates,
            "errors": errors,
            "error_count": len(errors),
        }

    def delete_transaction(self, transaction_id: int) -> bool:
        cursor = self._connection.execute(
            "DELETE FROM transactions WHERE id = ?",
            (transaction_id,),
        )
        self._connection.commit()
        return cursor.rowcount == 1
