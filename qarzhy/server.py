from __future__ import annotations

import json
import logging
import sqlite3
import tempfile
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Callable
from urllib.parse import parse_qs, urlparse

from qarzhy.domain import CATEGORIES, INCOME_CATEGORIES
from qarzhy.exporters import BasicCsvExporter, SafeCsvExporter, XlsxExporter
from qarzhy.i18n import (
    category_label,
    cost_center_label,
    localize_error,
    normalize_language,
    text,
)
from qarzhy.money import CURRENCY_MINOR_UNITS, InputError
from qarzhy.patterns import NoComparisonStrategy, PreviousCalendarMonthStrategy
from qarzhy.repository import FinanceRepository, SQLiteRepository
from qarzhy.storage import (
    connect,
)
from qarzhy.web import render_page

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

_STATIC_ASSETS = {
    "/brand.svg": ("image/svg+xml; charset=utf-8", "brand.svg"),
    "/manifest.webmanifest": (
        "application/manifest+json; charset=utf-8",
        "manifest.webmanifest",
    ),
    "/sw.js": ("text/javascript; charset=utf-8", "sw.js"),
    "/offline.html": ("text/html; charset=utf-8", "offline.html"),
    "/icons/icon-192.png": ("image/png", "icons/icon-192.png"),
    "/icons/icon-512.png": ("image/png", "icons/icon-512.png"),
}


def _minor_text(amount_minor: int, currency: str) -> str:
    minor_units = CURRENCY_MINOR_UNITS[currency]
    if minor_units == 0:
        return str(amount_minor)
    scale = 10**minor_units
    return f"{amount_minor // scale}.{amount_minor % scale:0{minor_units}d}"


def edition_week(edition: str) -> int:
    if edition == "full":
        return 8
    if edition.startswith("week") and edition[4:].isdigit():
        week = int(edition[4:])
        if 1 <= week <= 8:
            return week
    return 0


def create_database_backup(connection: sqlite3.Connection) -> bytes:
    with tempfile.TemporaryDirectory(prefix="qarzhy-backup-") as temp_dir:
        snapshot_path = Path(temp_dir) / "qarzhy.sqlite3"
        snapshot = sqlite3.connect(snapshot_path)
        try:
            connection.backup(snapshot)
            snapshot.commit()
        finally:
            snapshot.close()
        return snapshot_path.read_bytes()


def _populate_demo_database(connection: sqlite3.Connection) -> None:
    repository = SQLiteRepository(connection)
    centers = {row["name"]: row["id"] for row in repository.cost_centers()}
    today = date.today()
    month = today.strftime("%Y-%m")
    sample_transactions = (
        ("income", "650000", "Зарплата", "Учебный пример: доход", 1, "Общие", "KZT", "1"),
        ("expense", "180000", "Жильё", "Учебный пример: жильё", min(3, today.day), "Администрация", "KZT", "1"),
        ("expense", "24500", "Еда", "Учебный пример: продукты", min(8, today.day), "Операции", "KZT", "1"),
        ("expense", "6800", "Транспорт", "Учебный пример: поездки", min(11, today.day), "Продажи", "KZT", "1"),
        ("expense", "75", "Покупки", "Учебный пример: покупка в USD", min(14, today.day), "Операции", "USD", "450"),
        ("income", "45000", "Другое", "Учебный пример: дополнительный доход", min(16, today.day), "Продажи", "KZT", "1"),
        ("expense", "22.50", "Развлечения", "Учебный пример: досуг в EUR", today.day, "Общие", "EUR", "490"),
    )
    repository.set_exchange_rate("USD", "450")
    repository.set_exchange_rate("EUR", "490")
    for kind, amount, category, description, day, center, currency, rate in sample_transactions:
        repository.add_transaction(
            {
                "kind": kind,
                "amount": amount,
                "category": category,
                "description": description,
                "occurred_on": today.replace(day=day).isoformat(),
                "cost_center_id": centers[center],
                "currency": currency,
                "fx_rate": rate,
            }
        )
    for category, amount, center in (
        ("Жильё", "210000", "Администрация"),
        ("Еда", "60000", "Операции"),
        ("Транспорт", "25000", "Продажи"),
        ("Покупки", "50000", "Операции"),
        ("Развлечения", "40000", "Общие"),
    ):
        repository.set_budget(month, category, amount, centers[center])


def initialize_demo_database(database: Path) -> None:
    connection = connect(database)
    try:
        count = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        if count == 0:
            _populate_demo_database(connection)
    finally:
        connection.close()


def reset_demo_database(database: Path) -> None:
    connection = connect(database)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DELETE FROM import_fingerprints")
        connection.execute("DELETE FROM budget_plans")
        connection.execute("DELETE FROM budgets")
        connection.execute("DELETE FROM transactions")
        connection.execute("DELETE FROM exchange_rates WHERE currency <> 'KZT'")
        connection.execute(
            "UPDATE exchange_rates SET kzt_per_unit = '1' WHERE currency = 'KZT'"
        )
        connection.execute("DELETE FROM sqlite_sequence WHERE name = 'transactions'")
        connection.commit()
        _populate_demo_database(connection)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def make_handler(
    database: Path,
    edition: str = "full",
    repository_factory: Callable[[sqlite3.Connection], FinanceRepository] = SQLiteRepository,
    demo_url: str | None = None,
    demo_mode: bool = False,
    main_url: str | None = None,
):
    week = edition_week(edition)

    class Handler(BaseHTTPRequestHandler):
        server_version = "QarzhyLocal/1.0"

        def log_message(self, format: str, *args: object) -> None:
            logging.info("%s %s", self.address_string(), format % args)

        def send_body(
            self,
            body: bytes,
            content_type: str,
            status: int = 200,
            cache_control: str = "no-store",
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", cache_control)
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, value: object, status: int = 200) -> None:
            def localize_errors(item: object) -> object:
                if isinstance(item, dict):
                    localized = {}
                    for key, child in item.items():
                        if key == "error" and isinstance(child, str):
                            localized[key] = localize_error(child, self.language())
                        elif key == "errors" and isinstance(child, list):
                            localized[key] = [
                                localize_error(message, self.language())
                                if isinstance(message, str)
                                else localize_errors(message)
                                for message in child
                            ]
                        else:
                            localized[key] = localize_errors(child)
                    return localized
                if isinstance(item, list):
                    return [localize_errors(child) for child in item]
                return item

            value = localize_errors(value)
            body = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_body(body, "application/json; charset=utf-8", status)

        def language(self) -> str:
            requested = self.headers.get("X-Language")
            if requested is None:
                requested = parse_qs(urlparse(self.path).query).get("lang", ["ru"])[0]
            return normalize_language(requested)

        def send_download(self, body: bytes, content_type: str, filename: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def read_json(self, max_bytes: int = 16_384) -> object:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise InputError("Некорректный размер запроса.") from None
            if length <= 0 or length > max_bytes:
                raise InputError("Размер запроса недопустим.")
            try:
                return json.loads(self.rfile.read(length))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise InputError("Не удалось прочитать данные запроса.") from None

        def with_database(self, callback):
            connection = connect(database)
            try:
                return callback(connection)
            finally:
                connection.close()

        def do_GET(self) -> None:
            url = urlparse(self.path)
            params = parse_qs(url.query)
            month = params.get("month", [date.today().strftime("%Y-%m")])[0]
            language = normalize_language(params.get("lang", ["ru"])[0])
            try:
                if url.path == "/":
                    def load_page_data(db):
                        repository = repository_factory(db)
                        return repository.cost_centers(), repository.exchange_rates()

                    page_data = (
                        self.with_database(load_page_data)
                        if week >= 2
                        else ([], [])
                    )
                    self.send_body(
                        render_page(
                            CATEGORIES,
                            INCOME_CATEGORIES,
                            edition,
                            week,
                            language,
                            page_data[0],
                            page_data[1],
                            demo_url,
                            demo_mode,
                            main_url,
                        ).encode("utf-8"),
                        "text/html; charset=utf-8",
                    )
                elif url.path == "/api/dashboard":
                    if week < 2:
                        self.send_json({"error": "Функция недоступна."}, 403)
                        return
                    strategy = (
                        PreviousCalendarMonthStrategy()
                        if week >= 7
                        else NoComparisonStrategy()
                    )

                    def query_integer(key: str, default: int) -> int:
                        raw = params.get(key, [str(default)])[0]
                        if not raw.isascii() or not raw.isdecimal() or len(raw) > 8:
                            raise InputError("Параметр страницы должен быть числом.")
                        return int(raw)

                    raw_center = params.get("cost_center_id", [""])[0]
                    if raw_center and (
                        not raw_center.isascii()
                        or not raw_center.isdecimal()
                        or len(raw_center) > 12
                    ):
                        raise InputError("Выберите центр затрат.")
                    cost_center_id = int(raw_center) if raw_center else None
                    result = self.with_database(
                        lambda db: repository_factory(db).dashboard(
                            month,
                            strategy,
                            query_integer("page", 1),
                            query_integer("page_size", 50),
                            params.get("search", [""])[0],
                            params.get("kind", [None])[0],
                            params.get("category", [None])[0],
                            cost_center_id,
                        )
                    )
                    if week < 3:
                        result["income"] = 0
                        result["expense"] = 0
                        result["balance"] = 0
                        result["categories"] = []
                    if week < 4:
                        result["budgets"] = []
                        result["plan_fact"] = []
                        result["cost_center_summary"] = []
                    if week < 7:
                        result["previous_income"] = 0
                        result["previous_expense"] = 0
                    self.send_json(result)
                elif url.path == "/api/export.csv":
                    if week < 5:
                        self.send_json({"error": "Экспорт доступен в полной версии."}, 403)
                        return
                    result = self.with_database(
                        lambda db: repository_factory(db).transactions_for_month(month)
                    )
                    labels = [
                        text("csv_date", language),
                        text("csv_type", language),
                        text("csv_category", language),
                        text("csv_cost_center", language),
                        text("csv_description", language),
                        text("csv_original_amount", language),
                        text("csv_currency", language),
                        text("csv_fx_rate", language),
                        text("csv_amount_kzt", language),
                    ]
                    rows = [
                        [
                            row["occurred_on"],
                            text(
                                "income_kind" if row["kind"] == "income" else "expense_kind",
                                language,
                            ),
                            category_label(row["category"], language),
                            cost_center_label(row["cost_center"], language),
                            row["description"],
                            _minor_text(
                                row["original_amount_minor"],
                                row["original_currency"],
                            ),
                            row["original_currency"],
                            row["fx_rate"],
                            f'{row["amount_tiyn"] // 100}.{row["amount_tiyn"] % 100:02d}',
                        ]
                        for row in result
                    ]
                    exporter = SafeCsvExporter(BasicCsvExporter())
                    body = exporter.export(labels, rows).encode("utf-8")
                    self.send_body(body, "text/csv; charset=utf-8")
                elif url.path == "/api/export.xlsx":
                    if week < 5:
                        self.send_json({"error": "Экспорт доступен в полной версии."}, 403)
                        return

                    def report_data(db):
                        repository = repository_factory(db)
                        return (
                            repository.transactions_for_month(month),
                            repository.dashboard(month),
                        )

                    transactions, dashboard = self.with_database(report_data)
                    income = sum(
                        row["amount_tiyn"]
                        for row in transactions
                        if row["kind"] == "income"
                    )
                    expense = sum(
                        row["amount_tiyn"]
                        for row in transactions
                        if row["kind"] == "expense"
                    )

                    labels = [
                        text("xlsx_summary_header", language),
                        text("xlsx_value_header", language),
                        text("xlsx_period", language),
                        text("income", language),
                        text("expense", language),
                        text("balance", language),
                        text("xlsx_transaction_count", language),
                    ]
                    summary_values = [
                        month,
                        income,
                        expense,
                        income - expense,
                        len(transactions),
                    ]
                    headers = [
                        text("csv_date", language),
                        text("csv_type", language),
                        text("csv_category", language),
                        text("cost_center", language),
                        text("csv_description", language),
                        text("csv_original_amount", language),
                        text("csv_currency", language),
                        text("csv_fx_rate", language),
                        text("csv_amount_kzt", language),
                    ]
                    rows = [
                        [
                            row["occurred_on"],
                            text(
                                "income_kind" if row["kind"] == "income" else "expense_kind",
                                language,
                            ),
                            category_label(row["category"], language),
                            cost_center_label(row["cost_center"], language),
                            row["description"],
                            Decimal(row["original_amount_minor"])
                            / (
                                Decimal(10)
                                ** CURRENCY_MINOR_UNITS[row["original_currency"]]
                            ),
                            row["original_currency"],
                            row["fx_rate"],
                            row["amount_tiyn"],
                        ]
                        for row in transactions
                    ]
                    body = XlsxExporter().export(
                        labels,
                        summary_values,
                        headers,
                        rows,
                        text("xlsx_summary_title", language),
                        text("xlsx_transactions_title", language),
                        f'{text("xlsx_period", language)}: {month} · {text("xlsx_subtitle", language)}',
                        [
                            text("csv_category", language),
                            text("cost_center", language),
                            text("plan", language),
                            text("fact", language),
                            f'{text("remaining", language)} / {text("overrun", language)}',
                            text("variance", language),
                        ],
                        [
                            [
                                category_label(row["category"], language),
                                cost_center_label(row["cost_center"], language),
                                row["plan"] if row["has_plan"] else "—",
                                row["fact"],
                                row["remaining"] - row["overrun"]
                                if row["has_plan"]
                                else "—",
                                row["variance"]
                                if row["has_plan"]
                                else text("no_plan", language),
                            ]
                            for row in dashboard["plan_fact"]
                        ],
                        text("xlsx_plan_fact_title", language),
                    )
                    self.send_download(
                        body,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        f"qarzhy_report_{month}.xlsx",
                    )
                elif url.path == "/api/templates":
                    if week < 8:
                        self.send_json({"error": "Функция доступна в полной версии."}, 403)
                        return
                    templates = self.with_database(
                        lambda db: repository_factory(db).operation_templates()
                    )
                    self.send_json({"templates": templates})
                elif url.path == "/api/backup":
                    if week < 8:
                        self.send_json(
                            {"error": "Функция недоступна."},
                            403,
                        )
                        return
                    backup = self.with_database(create_database_backup)
                    filename = f"qarzhy_backup_{date.today():%Y%m%d}.sqlite3"
                    self.send_download(
                        backup, "application/vnd.sqlite3", filename
                    )
                elif url.path in _STATIC_ASSETS:
                    content_type, relative_path = _STATIC_ASSETS[url.path]
                    asset = Path(__file__).parent / "static" / relative_path
                    self.send_body(
                        asset.read_bytes(),
                        content_type,
                        cache_control="public, max-age=3600",
                    )
                else:
                    self.send_json({"error": "Страница не найдена."}, 404)
            except InputError as error:
                self.send_json({"error": str(error)}, 400)
            except sqlite3.Error:
                logging.exception("Database error serving %s", url.path)
                self.send_json({"error": "Ошибка локальной базы данных."}, 500)
            except OSError:
                logging.exception("File error serving %s", url.path)
                self.send_json({"error": "Не удалось подготовить файл для скачивания."}, 500)

        def do_POST(self) -> None:
            if self.path == "/api/demo/reset":
                if not demo_mode:
                    self.send_json({"error": "Страница не найдена."}, 404)
                    return
                try:
                    payload = self.read_json()
                    if payload != {}:
                        raise InputError("Некорректные данные запроса.")
                    reset_demo_database(database)
                    self.send_json({"reset": True})
                except InputError as error:
                    self.send_json({"error": str(error)}, 400)
                except sqlite3.Error:
                    logging.exception("Database error resetting the demo database")
                    self.send_json({"error": "Не удалось восстановить демонстрационные данные."}, 500)
                return
            try:
                if self.path == "/api/transactions" and week < 2:
                    self.send_json({"error": "Функция недоступна."}, 403)
                    return
                if self.path in {"/api/budgets", "/api/budgets/copy"} and week < 4:
                    self.send_json({"error": "Функция недоступна."}, 403)
                    return
                if self.path in {
                    "/api/fx-rates",
                    "/api/import/preview",
                    "/api/import/commit",
                    "/api/templates",
                } and week < 8:
                    self.send_json({"error": "Функция доступна в полной версии."}, 403)
                    return
                max_body = (
                    1_048_576
                    if self.path in {"/api/import/preview", "/api/import/commit"}
                    else 16_384
                )
                payload = self.read_json(max_body)
                if self.path == "/api/transactions":
                    new_id = self.with_database(
                        lambda db: repository_factory(db).add_transaction(payload)
                    )
                    self.send_json({"id": new_id}, 201)
                elif self.path == "/api/budgets":
                    if not isinstance(payload, dict):
                        raise InputError("Некорректные данные бюджета.")
                    self.with_database(
                        lambda db: repository_factory(db).set_budget(
                            payload.get("month", ""),
                            payload.get("category"),
                            payload.get("amount"),
                            payload.get("cost_center_id"),
                        )
                    )
                    self.send_json({"saved": True})
                elif self.path == "/api/budgets/copy":
                    if not isinstance(payload, dict):
                        raise InputError("Некорректные данные бюджета.")
                    target_month = payload.get("month", "")
                    if not isinstance(target_month, str):
                        raise InputError("Некорректные данные бюджета.")
                    source_month = PreviousCalendarMonthStrategy().comparison_month(
                        target_month
                    )
                    copied = self.with_database(
                        lambda db: repository_factory(db).copy_budget_plans_from_month(
                            source_month,
                            target_month,
                        )
                    )
                    self.send_json(
                        {
                            "source_month": source_month,
                            "target_month": target_month,
                            **copied,
                        }
                    )
                elif self.path == "/api/fx-rates":
                    if not isinstance(payload, dict):
                        raise InputError("Некорректные данные курса.")
                    self.with_database(
                        lambda db: repository_factory(db).set_exchange_rate(
                            payload.get("currency"),
                            payload.get("rate"),
                        )
                    )
                    self.send_json({"saved": True})
                elif self.path == "/api/import/preview":
                    if not isinstance(payload, dict):
                        raise InputError("Некорректные данные импорта.")
                    result = self.with_database(
                        lambda db: repository_factory(db).preview_import(
                            payload.get("records")
                        )
                    )
                    self.send_json(result)
                elif self.path == "/api/import/commit":
                    if not isinstance(payload, dict):
                        raise InputError("Некорректные данные импорта.")
                    result = self.with_database(
                        lambda db: repository_factory(db).import_transactions(
                            payload.get("records")
                        )
                    )
                    self.send_json(result, 201)
                elif self.path == "/api/templates":
                    if not isinstance(payload, dict):
                        raise InputError("Некорректные данные операции.")
                    template_id = self.with_database(
                        lambda db: repository_factory(db).save_operation_template(
                            payload.get("name"),
                            payload.get("operation"),
                        )
                    )
                    self.send_json({"id": template_id}, 201)
                else:
                    self.send_json({"error": "Страница не найдена."}, 404)
            except InputError as error:
                self.send_json({"error": str(error)}, 400)
            except sqlite3.Error:
                logging.exception("Database error saving %s", self.path)
                self.send_json({"error": "Не удалось сохранить запись в базе данных."}, 500)

        def do_PUT(self) -> None:
            if week < 6:
                self.send_json({"error": "Функция недоступна."}, 403)
                return
            url = urlparse(self.path)
            prefix = "/api/transactions/"
            if not url.path.startswith(prefix):
                self.send_json({"error": "Страница не найдена."}, 404)
                return
            raw_id = url.path[len(prefix):]
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 12:
                self.send_json({"error": "Некорректный номер записи."}, 400)
                return
            try:
                payload = self.read_json()
                updated = self.with_database(
                    lambda db: repository_factory(db).update_transaction(
                        int(raw_id),
                        payload,
                    )
                )
                if not updated:
                    self.send_json({"error": "Запись уже удалена или не найдена."}, 404)
                    return
                self.send_json({"updated": True})
            except InputError as error:
                self.send_json({"error": str(error)}, 400)
            except sqlite3.Error:
                logging.exception("Database error updating transaction %s", raw_id)
                self.send_json({"error": "Не удалось обновить запись в базе данных."}, 500)

        def do_DELETE(self) -> None:
            url = urlparse(self.path)
            template_prefix = "/api/templates/"
            if url.path.startswith(template_prefix):
                if week < 8:
                    self.send_json({"error": "Функция доступна в полной версии."}, 403)
                    return
                raw_id = url.path[len(template_prefix):]
                if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 12:
                    self.send_json({"error": "Некорректный номер шаблона."}, 400)
                    return
                try:
                    deleted = self.with_database(
                        lambda db: repository_factory(db).delete_operation_template(
                            int(raw_id)
                        )
                    )
                    if not deleted:
                        self.send_json({"error": "Шаблон не найден."}, 404)
                        return
                    self.send_json({"deleted": True})
                except sqlite3.Error:
                    logging.exception("Database error deleting template %s", raw_id)
                    self.send_json({"error": "Не удалось удалить шаблон."}, 500)
                return
            if week < 6:
                self.send_json({"error": "Функция недоступна."}, 403)
                return
            prefix = "/api/transactions/"
            if not url.path.startswith(prefix):
                self.send_json({"error": "Страница не найдена."}, 404)
                return
            raw_id = url.path[len(prefix):]
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 12:
                self.send_json({"error": "Некорректный номер записи."}, 400)
                return
            try:
                deleted = self.with_database(
                    lambda db: repository_factory(db).delete_transaction(int(raw_id))
                )
                if not deleted:
                    self.send_json({"error": "Запись уже удалена или не найдена."}, 404)
                    return
                self.send_json({"deleted": True})
            except sqlite3.Error:
                logging.exception("Database error deleting transaction %s", raw_id)
                self.send_json({"error": "Не удалось удалить запись."}, 500)

    return Handler


def delete_transaction(connection: sqlite3.Connection, transaction_id: int) -> bool:
    return SQLiteRepository(connection).delete_transaction(transaction_id)


def serve(host: str, port: int, database: Path, edition: str = "full") -> None:
    if edition_week(edition) >= 2:
        connection = connect(database)
        connection.close()
    demo_database = database.with_name(
        f"{database.stem}_demo{database.suffix or '.sqlite3'}"
    )
    if database.resolve() == demo_database.resolve():
        raise ValueError("The demo database must be separate from the working database.")
    initialize_demo_database(demo_database)

    server = ThreadingHTTPServer((host, port), BaseHTTPRequestHandler)
    main_url = f"http://{host}:{server.server_port}"
    demo_server = ThreadingHTTPServer(
        (host, 0),
        make_handler(
            demo_database,
            "full",
            demo_mode=True,
            main_url=main_url,
        ),
    )
    demo_url = f"http://{host}:{demo_server.server_port}"
    server.RequestHandlerClass = make_handler(
        database,
        edition,
        demo_url=demo_url,
    )
    demo_worker = Thread(
        target=demo_server.serve_forever,
        name="qarzhy-demo-server",
        daemon=True,
    )
    logging.info(
        "Qarzhy KZ запущен: %s; база: %s; демо: %s; база демо: %s",
        main_url,
        database,
        demo_url,
        demo_database,
    )
    try:
        demo_worker.start()
        server.serve_forever()
    except KeyboardInterrupt:
        logging.info("Сервер остановлен пользователем.")
    finally:
        if demo_worker.is_alive():
            demo_server.shutdown()
        demo_server.server_close()
        server.server_close()
