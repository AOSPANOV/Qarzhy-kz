from __future__ import annotations

import io
import json
import logging
import sqlite3
import tempfile
import threading
import unittest
import zipfile
from contextlib import closing
from datetime import date
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qarzhy.domain import CATEGORIES, INCOME_CATEGORIES, TransactionFactory
from qarzhy.exporters import BasicCsvExporter, SafeCsvExporter, XlsxExporter
from qarzhy.i18n import (
    category_label,
    cost_center_label,
    demo_description_labels,
    localize_error,
    month_names,
    normalize_language,
    text,
)
from qarzhy.money import (
    CURRENCY_MINOR_UNITS,
    InputError,
    convert_to_tenge,
    parse_currency_minor,
)
from qarzhy.patterns import (
    BudgetLimit,
    BudgetStatus,
    NoComparisonStrategy,
    PreviousCalendarMonthStrategy,
)
from qarzhy.repository import SQLiteRepository
from qarzhy.server import initialize_demo_database, make_handler, serve
from qarzhy.storage import connect
from qarzhy.web import render_page


class ApplicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.connection = connect(Path(self.temp_dir.name) / "test.sqlite3")
        self.repository = SQLiteRepository(self.connection)

    def tearDown(self) -> None:
        self.connection.close()
        self.temp_dir.cleanup()

    def test_startup_log_does_not_show_week_label(self) -> None:
        class FakeServer:
            next_port = 8765

            def __init__(self, _address: tuple[str, int], _handler: type) -> None:
                self.server_port = FakeServer.next_port
                FakeServer.next_port += 1

            def serve_forever(self) -> None:
                raise KeyboardInterrupt

            def server_close(self) -> None:
                pass

        with (
            patch("qarzhy.server.ThreadingHTTPServer", FakeServer),
            patch("qarzhy.server.Thread", return_value=Mock(is_alive=Mock(return_value=False))),
            patch("qarzhy.server.connect", return_value=Mock()),
            patch("qarzhy.server.initialize_demo_database"),
            patch("qarzhy.server.make_handler", return_value=BaseHTTPRequestHandler),
            self.assertLogs(logging.getLogger(), level="INFO") as captured,
        ):
            serve("127.0.0.1", 8765, Path(self.temp_dir.name) / "qarzhy.sqlite3")

        startup_line = next(line for line in captured.output if "запущен:" in line)
        self.assertIn("Qarzhy KZ запущен:", startup_line)
        self.assertNotRegex(startup_line, r"(?i)\b(?:неделя|week)\s*\d*")

    def transaction(
        self,
        kind: str,
        amount: str,
        day: date,
        note: str = "",
        cost_center_id: int | None = None,
    ) -> dict:
        payload = {
            "kind": kind,
            "amount": amount,
            "category": "Зарплата" if kind == "income" else "Еда",
            "occurred_on": day.isoformat(),
            "description": note,
        }
        if cost_center_id is not None:
            payload["cost_center_id"] = cost_center_id
        return payload

    def test_factory_converts_money_and_rejects_future_dates(self) -> None:
        factory = TransactionFactory()
        transaction = factory.create(
            self.transaction("expense", "10,25", date.today(), " lunch ")
        )
        self.assertEqual(transaction.amount_tiyn, 1025)
        self.assertEqual(transaction.description, "lunch")

        with self.assertRaises(InputError):
            factory.create(self.transaction("expense", "10", date.max))
        with self.assertRaises(InputError):
            factory.create(
                self.transaction("expense", "10", date.today(), cost_center_id=0)
            )

    def test_currency_conversion_uses_minor_units_and_rounds_to_kzt_tiyn(self) -> None:
        factory = TransactionFactory()
        payload = self.transaction("expense", "12,34", date.today())
        payload.update({"currency": "USD", "fx_rate": "450.25"})
        transaction = factory.create(payload)
        self.assertEqual(transaction.original_amount_minor, 1234)
        self.assertEqual(transaction.original_currency, "USD")
        self.assertEqual(transaction.fx_rate, "450.25")
        self.assertEqual(transaction.amount_tiyn, 555_609)
        self.assertEqual(parse_currency_minor("1 234,56", "EUR"), 123_456)
        self.assertEqual(parse_currency_minor("1,234", "USD"), 123_400)
        self.assertEqual(parse_currency_minor("1,234,567.89", "USD"), 123_456_789)
        self.assertEqual(parse_currency_minor("¥1 234", "JPY"), 1234)
        self.assertEqual(convert_to_tenge(1234, "USD", "450.25"), 555_609)
        with self.assertRaises(InputError):
            parse_currency_minor("10", "XYZ")
        with self.assertRaises(InputError):
            parse_currency_minor("1,234,56", "USD")

    def test_manual_rate_is_snapshotted_on_each_transaction(self) -> None:
        self.repository.set_exchange_rate("USD", "500")
        payload = self.transaction("expense", "10", date.today())
        payload.update({"currency": "USD", "fx_rate": "500"})
        transaction_id = self.repository.add_transaction(payload)
        self.repository.set_exchange_rate("USD", "600")
        record = next(
            row
            for row in self.repository.transactions_for_month(
                date.today().strftime("%Y-%m")
            )
        )
        self.assertEqual(record["amount_tiyn"], 500_000)
        self.assertEqual(record["original_currency"], "USD")
        self.assertEqual(record["fx_rate"], "500")
        self.assertEqual(transaction_id, 1)

    def test_import_preview_deduplicates_and_commit_reports_invalid_rows(self) -> None:
        self.repository.set_exchange_rate("USD", "500")
        record = {
            "kind": "expense",
            "amount": "12,50",
            "category": "Еда",
            "occurred_on": date.today().strftime("%d.%m.%Y"),
            "description": "Imported lunch",
            "currency": "USD",
            "fx_rate": "",
            "cost_center_id": None,
            "external_reference": "BANK-0001",
        }
        records = [
            record,
            dict(record),
            {**record, "occurred_on": "not-a-date", "external_reference": "bad"},
        ]
        preview = self.repository.preview_import(records)
        self.assertEqual((preview["valid"], preview["duplicates"], preview["errors"]), (2, 1, 1))
        self.assertFalse(preview["rows"][0]["duplicate"])
        self.assertTrue(preview["rows"][1]["duplicate"])
        result = self.repository.import_transactions(records)
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["duplicates"], [2])
        self.assertEqual(result["error_count"], 1)

        forced = self.repository.import_transactions(
            [{**record, "force_duplicate": True}]
        )
        self.assertEqual(forced["imported"], 1)
        self.assertEqual(
            len(self.repository.transactions_for_month(date.today().strftime("%Y-%m"))),
            2,
        )

    def test_dashboard_first_run_count_includes_other_months(self) -> None:
        self.repository.add_transaction(
            self.transaction("expense", "10", date(2000, 1, 1), "Old record")
        )
        dashboard = self.repository.dashboard(date.today().strftime("%Y-%m"))
        self.assertEqual(dashboard["transaction_page"]["total"], 0)
        self.assertEqual(dashboard["total_transaction_count"], 1)

    def test_rendered_page_has_localized_drawer_and_product_help(self) -> None:
        faq_ready_phrases = {
            "ru": "подготовлен к подключению",
            "en": "prepared for connection",
            "kk": "қосылуға дайын",
        }
        for language in ("ru", "en", "kk"):
            page = render_page(
                CATEGORIES,
                INCOME_CATEGORIES,
                language=language,
                demo_url="http://127.0.0.1:12345",
            )
            self.assertIn('aria-controls="app-drawer"', page)
            self.assertIn('role="dialog" aria-modal="true"', page)
            self.assertIn(
                f'<nav class="drawer-nav" aria-label="{text("drawer_title", language)}">',
                page,
            )
            self.assertIn("event.key==='Escape'", page)
            self.assertIn("event.key!=='Tab'", page)
            self.assertIn("section.inert=open", page)
            self.assertIn("section.setAttribute('aria-hidden','true')", page)
            self.assertIn("section.removeAttribute('aria-hidden')", page)
            self.assertIn("--muted:#566273", page)
            self.assertIn("min-width:44px;min-height:44px", page)
            self.assertIn(".language-select{min-height:44px", page)
            self.assertIn(".theme-toggle{min-height:44px", page)
            self.assertIn(".demo-open{min-height:44px", page)
            self.assertIn(".drawer-link{width:100%;min-height:44px", page)
            self.assertIn(".btn{min-height:44px", page)
            self.assertIn('data-drawer-target="guide"', page)
            self.assertIn('aria-controls="tab-guide"', page)
            self.assertIn('aria-current="page"', page)
            self.assertNotIn('role="tablist"', page)
            self.assertNotIn('class="tab-nav"', page)
            self.assertIn(text("about_copyright", language), page)
            self.assertIn(text("date_month", language), page)
            self.assertIn(text("guide_templates", language), page)
            self.assertIn(text("guide_settings", language), page)
            self.assertIn(text("guide_mobile", language), page)
            self.assertIn(faq_ready_phrases[language], text("guide_mobile", language))
            self.assertIn(text("guide_example_title", language), page)
            self.assertIn(text("guide_example", language), page)
            self.assertIn(category_label("Еда", language), text("guide_example", language))
            self.assertIn(cost_center_label("Операции", language), text("guide_example", language))
            self.assertIn(text("about_privacy_title", language), page)
            self.assertIn(text("about_privacy", language), page)
            self.assertIn(text("about_limits_title", language), page)
            self.assertIn(text("about_limits", language), page)
            self.assertIn(faq_ready_phrases[language], text("about_limits", language))
            self.assertIn(text("about_features", language), page)
            self.assertNotIn('class="foot"', page)
            self.assertIn(f'"amount": "{text("amount", language)}"', page)
            self.assertIn(month_names(language)[0], page)
            self.assertIn('id="starting-section"', page)
            self.assertIn('id="compact-mode"', page)
            self.assertIn('id="template-select"', page)
            self.assertNotIn('type="date"', page)
            self.assertNotIn('type="month"', page)
            self.assertIn("Kaspi", page)

    def test_csv_fallback_and_required_field_messages_are_localized(self) -> None:
        expected = {
            "ru": {
                "import_column_fallback": "Колонка {number}",
                "import_no_rows": "В файле нет строк для предварительной проверки.",
                "required_field": "Заполните это поле.",
            },
            "en": {
                "import_column_fallback": "Column {number}",
                "import_no_rows": "No rows to preview.",
                "required_field": "Please fill out this field.",
            },
            "kk": {
                "import_column_fallback": "{number}-баған",
                "import_no_rows": "Алдын ала тексеруге арналған жолдар жоқ.",
                "required_field": "Бұл өрісті толтырыңыз.",
            },
        }
        for language, translations in expected.items():
            page = render_page(CATEGORIES, INCOME_CATEGORIES, language=language)
            for key, value in translations.items():
                self.assertEqual(text(key, language), value)
                self.assertIn(f'"{key}": "{value}"', page)
            self.assertEqual(
                text("import_column_fallback", language).format(number=2),
                {"ru": "Колонка 2", "en": "Column 2", "kk": "2-баған"}[language],
            )
            self.assertIn(
                "labels.import_column_fallback.replace('{number}',String(index+1))",
                page,
            )
            self.assertIn("localizeRequiredFieldValidation();", page)
            self.assertIn("field.addEventListener('input',update)", page)
            self.assertIn("root.querySelectorAll('input:not([type=\"hidden\"]),select')", page)
            self.assertIn("field.setCustomValidity", page)
            self.assertIn("localizeRequiredFieldValidation($('import-columns'))", page)
            self.assertIn(
                "occurredMonth.setCustomValidity(occurredMonth.value?'':labels.required_field)",
                page,
            )
            self.assertIn(
                "occurredYear.setCustomValidity(occurredYear.value?'':labels.required_field)",
                page,
            )
            self.assertNotIn("Column ${index+1}", page)

    def test_demo_transaction_descriptions_follow_selected_language(self) -> None:
        source = "Учебный пример: доход"
        expected = {
            "ru": "Учебный пример: доход",
            "en": "Sample: income",
            "kk": "Үлгі: кіріс",
        }
        for language, label in expected.items():
            with self.subTest(language=language):
                self.assertEqual(demo_description_labels(language)[source], label)
                page = render_page(
                    CATEGORIES,
                    INCOME_CATEGORIES,
                    language=language,
                    demo_mode=True,
                )
                self.assertIn(f'"{source}": "{label}"', page)
                self.assertIn("transactionDescription(row.description)", page)

    def test_operation_templates_preserve_fields_and_reject_duplicate_names(self) -> None:
        sales_id = next(
            center["id"]
            for center in self.repository.cost_centers()
            if center["name"] == "Продажи"
        )
        self.repository.set_exchange_rate("USD", "500")
        payload = self.transaction(
            "expense", "12.34", date.today(), "Taxi to meeting", sales_id
        )
        payload.update({"currency": "USD", "fx_rate": "500"})

        template_id = self.repository.save_operation_template("Work taxi", payload)
        template = self.repository.operation_templates()[0]
        self.assertEqual(template["id"], template_id)
        self.assertEqual(template["kind"], "expense")
        self.assertEqual(template["category"], "Еда")
        self.assertEqual(template["original_amount_minor"], 1234)
        self.assertEqual(template["original_currency"], "USD")
        self.assertEqual(template["fx_rate"], "500")
        self.assertEqual(template["cost_center_id"], sales_id)
        self.assertEqual(template["description"], "Taxi to meeting")

        with self.assertRaises(InputError):
            self.repository.save_operation_template("WORK TAXI", payload)
        self.assertTrue(self.repository.delete_operation_template(template_id))
        self.assertFalse(self.repository.delete_operation_template(template_id))
        self.assertEqual(self.repository.operation_templates(), [])

    def test_demo_server_keeps_sample_changes_out_of_working_database(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            main_database = Path(temp_dir) / "work.sqlite3"
            demo_database = Path(temp_dir) / "work_demo.sqlite3"
            initialize_demo_database(demo_database)

            main_server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                BaseHTTPRequestHandler,
            )
            main_url = f"http://127.0.0.1:{main_server.server_port}"
            demo_server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(demo_database, "full", demo_mode=True, main_url=main_url),
            )
            demo_url = f"http://127.0.0.1:{demo_server.server_port}"
            main_server.RequestHandlerClass = make_handler(
                main_database, "full", demo_url=demo_url
            )
            workers = [
                threading.Thread(target=server.serve_forever, daemon=True)
                for server in (main_server, demo_server)
            ]
            for worker in workers:
                worker.start()
            today = date.today()
            try:
                with urlopen(f"{main_url}/?lang=en") as response:
                    main_page = response.read().decode("utf-8")
                with urlopen(f"{demo_url}/?lang=en") as response:
                    demo_page = response.read().decode("utf-8")
                self.assertIn("Open demo", main_page)
                self.assertIn("Demonstration mode", demo_page)
                self.assertIn("Return to my data", demo_page)

                with urlopen(f"{demo_url}/api/dashboard?month={today:%Y-%m}") as response:
                    demo_data = json.loads(response.read())
                with urlopen(f"{main_url}/api/dashboard?month={today:%Y-%m}") as response:
                    main_data = json.loads(response.read())
                self.assertEqual(demo_data["total_transaction_count"], 7)
                self.assertEqual(main_data["total_transaction_count"], 0)

                reset_request = Request(
                    f"{demo_url}/api/demo/reset",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(reset_request) as response:
                    self.assertEqual(json.loads(response.read()), {"reset": True})
                with urlopen(f"{demo_url}/api/dashboard?month={today:%Y-%m}") as response:
                    reset_data = json.loads(response.read())
                self.assertEqual(reset_data["total_transaction_count"], 7)

                forbidden_reset = Request(
                    f"{main_url}/api/demo/reset",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as error:
                    urlopen(forbidden_reset)
                self.assertEqual(error.exception.code, 404)
                with urlopen(f"{main_url}/api/dashboard?month={today:%Y-%m}") as response:
                    unchanged_main = json.loads(response.read())
                self.assertEqual(unchanged_main["total_transaction_count"], 0)
            finally:
                for server in (demo_server, main_server):
                    server.shutdown()
                    server.server_close()
                for worker in workers:
                    worker.join(timeout=3)

    def test_month_strategy_handles_year_boundary_and_disabled_comparison(self) -> None:
        self.assertEqual(
            PreviousCalendarMonthStrategy().comparison_month("2026-01"),
            "2025-12",
        )
        self.assertIsNone(NoComparisonStrategy().comparison_month("2026-01"))

    def test_budget_states_have_distinct_thresholds(self) -> None:
        self.assertEqual(BudgetLimit.evaluate(79, 100).state.status, BudgetStatus.NORMAL)
        self.assertEqual(BudgetLimit.evaluate(80, 100).state.status, BudgetStatus.WARNING)
        self.assertEqual(BudgetLimit.evaluate(100, 100).state.status, BudgetStatus.EXCEEDED)

    def test_repository_calculates_totals_budgets_and_comparison(self) -> None:
        today = date.today()
        current_month = today.strftime("%Y-%m")
        current_day = today
        previous_month = PreviousCalendarMonthStrategy().comparison_month(current_month)
        previous_year, previous_number = map(int, previous_month.split("-"))
        previous_day = date(previous_year, previous_number, 1)

        self.repository.add_transaction(self.transaction("income", "1000", current_day))
        self.repository.add_transaction(self.transaction("expense", "80", current_day))
        self.repository.add_transaction(self.transaction("expense", "50", previous_day))
        self.repository.set_budget(current_month, "Еда", "100")

        result = self.repository.dashboard(current_month)
        self.assertEqual(result["income"], 100_000)
        self.assertEqual(result["expense"], 8_000)
        self.assertEqual(result["previous_expense"], 5_000)
        self.assertEqual(result["budgets"][0]["status"], "warning")
        self.assertEqual(result["budgets"][0]["progress"], 80)
        self.assertEqual(
            result["daily_flow"],
            [{"date": current_day.isoformat(), "income": 100_000, "expense": 8_000}],
        )

    def test_budget_copy_keeps_target_values_and_adds_only_missing_plans(self) -> None:
        centers = {row["name"]: row["id"] for row in self.repository.cost_centers()}
        self.repository.set_budget("2025-12", "Еда", "50", centers["Общие"])
        self.repository.set_budget("2025-12", "Еда", "30", centers["Продажи"])
        self.repository.set_budget("2026-01", "Еда", "80", centers["Общие"])

        result = self.repository.copy_budget_plans_from_month("2025-12", "2026-01")

        self.assertEqual(result, {"copied": 1, "skipped": 1})
        plans = {
            row["cost_center"]: row["plan"]
            for row in self.repository.dashboard("2026-01")["plan_fact"]
        }
        self.assertEqual(plans["Общие"], 8_000)
        self.assertEqual(plans["Продажи"], 3_000)
        with self.assertRaises(InputError):
            self.repository.copy_budget_plans_from_month("2026-01", "2026-01")

    def test_plan_fact_is_scoped_to_category_and_cost_center(self) -> None:
        today = date.today()
        month = today.strftime("%Y-%m")
        centers = {row["name"]: row["id"] for row in self.repository.cost_centers()}
        sales_id = centers["Продажи"]

        self.repository.add_transaction(
            self.transaction("expense", "60", today, cost_center_id=sales_id)
        )
        self.repository.add_transaction(
            self.transaction("expense", "80", today, cost_center_id=centers["Общие"])
        )
        self.repository.add_transaction(
            self.transaction(
                "expense", "7", today, cost_center_id=centers["Администрация"]
            )
        )
        self.repository.set_budget(month, "Еда", "50", sales_id)
        self.repository.set_budget(month, "Еда", "100", centers["Общие"])

        result = self.repository.dashboard(month)
        by_center = {row["cost_center"]: row for row in result["plan_fact"]}
        self.assertEqual(by_center["Продажи"]["plan"], 5_000)
        self.assertEqual(by_center["Продажи"]["fact"], 6_000)
        self.assertEqual(by_center["Продажи"]["overrun"], 1_000)
        self.assertEqual(by_center["Продажи"]["variance"], 1_000)
        self.assertEqual(by_center["Общие"]["remaining"], 2_000)
        self.assertEqual(by_center["Администрация"]["status"], "not_planned")
        center_summary = {
            row["cost_center"]: row for row in result["cost_center_summary"]
        }
        self.assertEqual(center_summary["Продажи"]["fact"], 6_000)
        self.assertEqual(center_summary["Продажи"]["variance"], 1_000)

    def test_legacy_database_migration_preserves_rows_and_budget_values(self) -> None:
        path = Path(self.temp_dir.name) / "legacy.sqlite3"
        month = date.today().strftime("%Y-%m")
        occurred_on = date.today().isoformat()
        with closing(sqlite3.connect(path)) as legacy:
            legacy.executescript(
                """
                CREATE TABLE transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                    amount_tiyn INTEGER NOT NULL CHECK(amount_tiyn > 0),
                    category TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    occurred_on TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE budgets (
                    month TEXT NOT NULL,
                    category TEXT NOT NULL,
                    amount_tiyn INTEGER NOT NULL CHECK(amount_tiyn > 0),
                    PRIMARY KEY (month, category)
                );
                """
            )
            legacy.execute(
                """
                INSERT INTO transactions(kind, amount_tiyn, category, description, occurred_on)
                VALUES ('expense', 12345, 'Еда', 'kept row', ?)
                """,
                (occurred_on,),
            )
            legacy.execute(
                "INSERT INTO budgets(month, category, amount_tiyn) VALUES (?, 'Еда', 20000)",
                (month,),
            )
            legacy.commit()

        with closing(connect(path)) as migrated:
            transaction_before = migrated.execute(
                """
                SELECT id, kind, amount_tiyn, category, description, occurred_on
                FROM transactions
                """
            ).fetchone()
            legacy_budget = migrated.execute(
                "SELECT month, category, amount_tiyn FROM budgets"
            ).fetchone()
            center_name = migrated.execute(
                """
                SELECT c.name FROM transactions AS t
                JOIN cost_centers AS c ON c.id = t.cost_center_id
                """
            ).fetchone()["name"]
            self.assertEqual(
                tuple(transaction_before),
                (1, "expense", 12345, "Еда", "kept row", occurred_on),
            )
            self.assertEqual(tuple(legacy_budget), (month, "Еда", 20000))
            self.assertEqual(center_name, "Общие")
            migrated_row = migrated.execute(
                """
                SELECT original_amount_minor, original_currency, fx_rate
                FROM transactions WHERE id = 1
                """
            ).fetchone()
            self.assertEqual(tuple(migrated_row), (12345, "KZT", "1"))
            self.assertEqual(
                migrated.execute("PRAGMA user_version").fetchone()[0],
                3,
            )

        with closing(connect(path)) as migrated:
            self.assertEqual(
                migrated.execute("SELECT COUNT(*) FROM budget_plans").fetchone()[0],
                1,
            )
            self.assertEqual(
                SQLiteRepository(migrated).dashboard(month)["plan_fact"][0]["fact"],
                12345,
            )

    def test_repository_updates_existing_transaction(self) -> None:
        transaction_id = self.repository.add_transaction(
            self.transaction("expense", "12", date.today(), "old note")
        )
        updated = self.transaction("expense", "25.75", date.today(), "corrected note")
        self.assertTrue(self.repository.update_transaction(transaction_id, updated))
        result = self.repository.dashboard(date.today().strftime("%Y-%m"))
        self.assertEqual(result["transactions"][0]["amount_tiyn"], 2575)
        self.assertEqual(result["transactions"][0]["description"], "corrected note")
        self.assertFalse(self.repository.update_transaction(999, updated))

    def test_pagination_covers_all_history_beyond_previous_limit(self) -> None:
        today = date.today()
        for _ in range(301):
            self.repository.add_transaction(self.transaction("expense", "1", today))

        month = today.strftime("%Y-%m")
        first = self.repository.dashboard(month, page=1, page_size=100)
        second = self.repository.dashboard(month, page=2, page_size=100)
        third = self.repository.dashboard(month, page=3, page_size=100)
        last = self.repository.dashboard(month, page=4, page_size=100)
        self.assertEqual(first["transaction_page"]["total"], 301)
        self.assertEqual(first["transaction_page"]["pages"], 4)
        self.assertEqual(len(first["transactions"]), 100)
        self.assertEqual(len(second["transactions"]), 100)
        self.assertEqual(len(third["transactions"]), 100)
        self.assertEqual(len(last["transactions"]), 1)
        self.assertEqual(
            len(
                {
                    row["id"]
                    for response in (first, second, third, last)
                    for row in response["transactions"]
                }
            ),
            301,
        )
        self.assertEqual(len(self.repository.transactions_for_month(month)), 301)

    def test_server_side_filters_and_page_bounds(self) -> None:
        today = date.today()
        month = today.strftime("%Y-%m")
        center = self.repository.cost_centers()[0]["id"]
        self.repository.add_transaction(
            self.transaction("expense", "10", today, "lunch", center)
        )
        self.repository.add_transaction(
            self.transaction("income", "20", today, "salary", center)
        )
        self.repository.add_transaction(
            self.transaction("expense", "5", today, "Магазин", center)
        )
        result = self.repository.dashboard(month, search="lunch", kind="expense")
        self.assertEqual(result["transaction_page"]["total"], 1)
        self.assertEqual(result["transactions"][0]["description"], "lunch")
        localized = self.repository.dashboard(month, search="МАГАЗИН")
        self.assertEqual(localized["transaction_page"]["total"], 1)
        self.assertEqual(localized["transactions"][0]["description"], "Магазин")
        self.assertEqual(
            self.repository.dashboard(month, search="%")["transaction_page"]["total"],
            0,
        )
        with self.assertRaises(InputError):
            self.repository.dashboard(month, page_size=101)
        with self.assertRaises(InputError):
            self.repository.preview_import([{}] * 501)

    def test_export_decorator_adds_bom_and_neutralizes_formulas(self) -> None:
        exporter = SafeCsvExporter(BasicCsvExporter())
        body = exporter.export(["Note"], [["  =1+1"]])
        self.assertTrue(body.startswith("\ufeff"))
        self.assertIn("'  =1+1", body)

    def test_xlsx_exporter_creates_styled_sheets_and_keeps_text_as_text(self) -> None:
        body = XlsxExporter().export(
            ["Metric", "Value", "Period", "Income", "Expenses", "Balance", "Count"],
            ["2026-03", 12_345, 5_000, -2_655, 2],
            ["Date", "Type", "Category", "Note", "Amount"],
            [["2026-03-05", "Expense", "Food", "=1+1", 1_025]],
            "Finance summary",
            "Transactions",
            "Report for March",
        )
        with zipfile.ZipFile(io.BytesIO(body)) as workbook:
            self.assertIsNone(workbook.testzip())
            for name in workbook.namelist():
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(workbook.read(name))
            summary_xml = workbook.read("xl/worksheets/sheet1.xml")
            transactions_xml = workbook.read("xl/worksheets/sheet2.xml")
            styles_xml = workbook.read("xl/styles.xml")

        namespace = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        summary = ET.fromstring(summary_xml)
        transactions = ET.fromstring(transactions_xml)
        styles = ET.fromstring(styles_xml)

        self.assertEqual(len(summary.findall(".//x:sheetData/x:row", namespace)), 8)
        self.assertEqual(summary.find(".//x:c[@r='B8']/x:v", namespace).text, "-26.55")
        self.assertEqual(
            transactions.find(".//x:c[@r='E5']/x:v", namespace).text,
            "10.25",
        )
        self.assertEqual(
            transactions.find(".//x:c[@r='D5']/x:is/x:t", namespace).text,
            "=1+1",
        )
        self.assertIsNotNone(transactions.find("x:autoFilter", namespace))
        self.assertEqual(
            styles.find("x:numFmts/x:numFmt", namespace).attrib["formatCode"],
            '#,##0.00 "₸"',
        )

    def test_locale_and_category_labels_are_available(self) -> None:
        self.assertEqual(normalize_language("kk-KZ"), "kk")
        self.assertEqual(category_label("Еда", "en"), "Food")
        self.assertEqual(cost_center_label("Продажи", "en"), "Sales")
        self.assertEqual(text("add_transaction", "kk"), "Операция қосу")
        self.assertIn(
            "Choose a category from the list.",
            localize_error("Выберите категорию из списка.", "en"),
        )

    def test_page_renders_each_supported_locale(self) -> None:
        from qarzhy.domain import CATEGORIES, INCOME_CATEGORIES

        centers = [
            {"id": 1, "name": "Общие"},
            {"id": 3, "name": "Продажи"},
        ]
        for language, phrase in (
            ("ru", "Добавить операцию"),
            ("en", "Add transaction"),
            ("kk", "Операция қосу"),
        ):
            with self.subTest(language=language):
                page = render_page(
                    CATEGORIES,
                    INCOME_CATEGORIES,
                    language=language,
                    cost_centers=centers,
                )
                income_label = text("income", language)
                expense_label = text("expense", language)
                self.assertIn(f'<html lang="{language}">', page)
                self.assertIn(phrase, page)
                self.assertIn('id="theme-toggle"', page)
                self.assertIn('id="drawer-toggle"', page)
                self.assertIn('data-drawer-target="transactions"', page)
                self.assertIn(text("nav_guide", language), page)
                self.assertIn(text("nav_about", language), page)
                self.assertIn('data-drawer-target="overview"', page)
                self.assertIn('data-drawer-target="export"', page)
                self.assertIn('id="export-xlsx"', page)
                self.assertIn('id="cost-center"', page)
                self.assertIn('id="budget-cost-center"', page)
                self.assertIn(f'"income": "{income_label}"', page)
                self.assertIn(f'"expense": "{expense_label}"', page)
                self.assertIn('src="/brand.svg"', page)
                self.assertIn('rel="icon" href="/brand.svg"', page)
                self.assertIn('id="plan-fact"', page)
                self.assertIn('id="cashflow-chart"', page)
                self.assertIn('id="copy-previous-budget"', page)
                self.assertIn("data-repeat", page)
                self.assertIn('id="transaction-search"', page)
                self.assertIn('id="page-previous"', page)
                self.assertIn('id="display-currency"', page)
                self.assertIn('id="fx-rate-form"', page)
                self.assertIn('id="import-file"', page)
                self.assertIn('rel="manifest"', page)
                self.assertIn("serviceWorker.register('/sw.js')", page)
                self.assertIn(cost_center_label("Продажи", language), page)

    def test_rendered_forms_are_balanced_and_not_nested(self) -> None:
        from qarzhy.domain import CATEGORIES, INCOME_CATEGORIES

        class FormParser(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.open_form = False
                self.form_ids: list[str] = []
                self.errors: list[str] = []

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                if tag != "form":
                    return
                if self.open_form:
                    self.errors.append("nested form")
                self.open_form = True
                form_id = dict(attrs).get("id")
                if form_id:
                    self.form_ids.append(form_id)

            def handle_endtag(self, tag: str) -> None:
                if tag != "form":
                    return
                if not self.open_form:
                    self.errors.append("unmatched closing form")
                self.open_form = False

        page = render_page(CATEGORIES, INCOME_CATEGORIES)
        parser = FormParser()
        parser.feed(page)
        parser.close()

        self.assertEqual(parser.errors, [])
        self.assertFalse(parser.open_form)
        self.assertEqual(
            parser.form_ids,
            ["transaction-form", "budget-form", "fx-rate-form"],
        )

    def test_launcher_entrypoints_include_server_guard_and_desktop_shortcut(self) -> None:
        project_root = Path(__file__).resolve().parents[2]
        batch = (project_root / "start.bat").read_text(encoding="utf-8")
        launcher = (
            project_root
            / "Полная_версия"
            / "ЗАПУСТИТЬ_ПОЛНУЮ_ВЕРСИЮ.ps1"
        ).read_text(encoding="utf-8")
        shortcut = (project_root / "Создать_ярлык.ps1").read_text(encoding="utf-8")
        icon = (
            project_root
            / "Полная_версия"
            / "qarzhy"
            / "static"
            / "icons"
            / "qarzhy.ico"
        )

        self.assertIn("ЗАПУСТИТЬ_ПОЛНУЮ_ВЕРСИЮ.ps1", batch)
        self.assertIn("Python 3.10", launcher)
        self.assertIn("Test-QarzhyServer", launcher)
        self.assertIn("Test-PortInUse", launcher)
        self.assertIn("GetFolderPath('Desktop')", shortcut)
        self.assertIn("TargetPath = $startPath", shortcut)
        self.assertIn("$shortcut.IconLocation = \"$iconPath,0\"", shortcut)
        self.assertTrue(icon.is_file())
        self.assertEqual(icon.read_bytes()[:4], b"\x00\x00\x01\x00")


class HttpIntegrationTests(unittest.TestCase):
    def test_currency_import_pagination_exports_and_pwa_routes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "extended.sqlite3"
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(database, "full"),
            )
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base_url = f"http://127.0.0.1:{server.server_port}"
            today = date.today().isoformat()

            def post_json(path: str, payload: dict) -> dict:
                request = Request(
                    base_url + path,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request) as response:
                    return json.loads(response.read())

            try:
                self.assertEqual(
                    post_json("/api/fx-rates", {"currency": "USD", "rate": "500"}),
                    {"saved": True},
                )
                post_json(
                    "/api/transactions",
                    {
                        "kind": "expense",
                        "amount": "10.50",
                        "currency": "USD",
                        "fx_rate": "500",
                        "category": "Еда",
                        "occurred_on": today,
                        "description": "Foreign currency",
                    },
                )
                imported_record = {
                    "kind": "income",
                    "amount": "2.50",
                    "currency": "USD",
                    "category": "Другое",
                    "occurred_on": today,
                    "description": "CSV deposit",
                    "external_reference": "STMT-42",
                }
                preview = post_json(
                    "/api/import/preview",
                    {"records": [imported_record, dict(imported_record)]},
                )
                self.assertEqual((preview["valid"], preview["duplicates"]), (2, 1))
                imported = post_json(
                    "/api/import/commit",
                    {"records": [imported_record, dict(imported_record)]},
                )
                self.assertEqual(imported["imported"], 1)
                self.assertEqual(imported["duplicates"], [2])

                month = today[:7]
                with urlopen(
                    f"{base_url}/api/dashboard?month={month}&page=1&page_size=1"
                ) as response:
                    first_page = json.loads(response.read())
                with urlopen(
                    f"{base_url}/api/dashboard?month={month}&page=2&page_size=1"
                ) as response:
                    second_page = json.loads(response.read())
                self.assertEqual(first_page["transaction_page"]["total"], 2)
                self.assertEqual(len(first_page["transactions"]), 1)
                self.assertEqual(len(second_page["transactions"]), 1)
                self.assertNotEqual(
                    first_page["transactions"][0]["id"],
                    second_page["transactions"][0]["id"],
                )

                with urlopen(f"{base_url}/api/export.csv?month={month}&lang=en") as response:
                    csv_body = response.read()
                self.assertIn(b"Original amount,Currency,KZT per unit", csv_body)
                self.assertIn(b"USD", csv_body)
                self.assertIn(b"5250.00", csv_body)

                with urlopen(f"{base_url}/api/export.xlsx?month={month}&lang=en") as response:
                    xlsx_body = response.read()
                with zipfile.ZipFile(io.BytesIO(xlsx_body)) as workbook:
                    transaction_sheet = workbook.read("xl/worksheets/sheet2.xml")
                self.assertIn(b"Original amount", transaction_sheet)
                self.assertIn(b"USD", transaction_sheet)
                self.assertIn(b"500", transaction_sheet)

                with urlopen(f"{base_url}/manifest.webmanifest") as response:
                    manifest = json.loads(response.read())
                    self.assertIn("standalone", manifest["display"])
                with urlopen(f"{base_url}/brand.svg") as response:
                    logo = response.read()
                    self.assertIn(b"<svg", logo)
                    self.assertIn(b"Qarzhy KZ", logo)
                with urlopen(f"{base_url}/sw.js") as response:
                    worker_script = response.read().decode("utf-8")
                self.assertIn('"/brand.svg"', worker_script)
                self.assertIn("qarzhy-static-shell-v3", worker_script)
                self.assertIn('if (url.pathname.startsWith("/api/")) return;', worker_script)
                self.assertNotIn('"/api/dashboard"', worker_script)
                with urlopen(f"{base_url}/offline.html") as response:
                    offline_page = response.read().decode("utf-8")
                self.assertIn("Qarzhy KZ", offline_page)
                self.assertIn("qarzhy-language", offline_page)
                self.assertIn('"/?lang="', offline_page)
                self.assertIn("Try again", offline_page)
                self.assertIn("Қайта қосылу", offline_page)
                for size in (192, 512):
                    with urlopen(f"{base_url}/icons/icon-{size}.png") as response:
                        image = response.read()
                    self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
                    self.assertEqual(int.from_bytes(image[16:20], "big"), size)
                    self.assertEqual(int.from_bytes(image[20:24], "big"), size)
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=3)

    def test_local_routes_support_languages_and_full_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "http.sqlite3"
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(database, "full"),
            )
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base_url = f"http://127.0.0.1:{server.server_port}"
            today = date.today()
            month = today.strftime("%Y-%m")
            try:
                with urlopen(f"{base_url}/?lang=en") as response:
                    page = response.read()
                    self.assertIn(b"Add transaction", page)
                    self.assertIn(b"Open demo", page)
                    self.assertIn(b"How to use and examples", page)
                    self.assertIn(b"About the project", page)
                    self.assertIn(b'id="cost-center"', page)
                    self.assertIn(b"Sales", page)

                with urlopen(f"{base_url}/api/dashboard?month={month}") as response:
                    initial_dashboard = json.loads(response.read())
                sales_id = next(
                    center["id"]
                    for center in initial_dashboard["cost_centers"]
                    if center["name"] == "Продажи"
                )
                general_id = next(
                    center["id"]
                    for center in initial_dashboard["cost_centers"]
                    if center["name"] == "Общие"
                )
                previous_month = PreviousCalendarMonthStrategy().comparison_month(month)
                with urlopen(f"{base_url}/api/templates") as response:
                    self.assertEqual(json.loads(response.read()), {"templates": []})

                template_payload = {
                    "name": "Work lunch",
                    "operation": {
                        "kind": "expense",
                        "amount": "12.34",
                        "category": "Еда",
                        "occurred_on": today.isoformat(),
                        "description": "Lunch near office",
                        "cost_center_id": sales_id,
                    },
                }
                template_request = Request(
                    f"{base_url}/api/templates",
                    data=json.dumps(template_payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with urlopen(template_request) as response:
                    template_id = json.loads(response.read())["id"]
                with urlopen(f"{base_url}/api/templates") as response:
                    templates = json.loads(response.read())["templates"]
                self.assertEqual(templates[0]["name"], "Work lunch")
                self.assertEqual(templates[0]["original_amount_minor"], 1234)

                duplicate_template = dict(template_payload, name="WORK LUNCH")
                duplicate_request = Request(
                    f"{base_url}/api/templates",
                    data=json.dumps(duplicate_template).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as duplicate_error:
                    urlopen(duplicate_request)
                self.assertIn(
                    "A template with this name already exists",
                    duplicate_error.exception.read().decode(),
                )

                delete_template = Request(
                    f"{base_url}/api/templates/{template_id}",
                    headers={"X-Language": "en"},
                    method="DELETE",
                )
                with urlopen(delete_template) as response:
                    self.assertEqual(json.loads(response.read()), {"deleted": True})

                payload = json.dumps(
                    {
                        "kind": "expense",
                        "amount": "1250.50",
                        "category": "Еда",
                        "occurred_on": today.isoformat(),
                        "description": "=1+1",
                        "cost_center_id": sales_id,
                    }
                ).encode("utf-8")
                request = Request(
                    f"{base_url}/api/transactions",
                    data=payload,
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with urlopen(request) as response:
                    transaction_id = json.loads(response.read())["id"]

                update_request = Request(
                    f"{base_url}/api/transactions/{transaction_id}",
                    data=json.dumps(
                        {
                            "kind": "expense",
                            "amount": "1300.75",
                            "category": "Еда",
                            "occurred_on": today.isoformat(),
                            "description": "updated lunch",
                            "cost_center_id": sales_id,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="PUT",
                )
                with urlopen(update_request) as response:
                    self.assertEqual(json.loads(response.read()), {"updated": True})

                bad_request = Request(
                    f"{base_url}/api/transactions",
                    data=json.dumps(
                        {
                            "kind": "unknown",
                            "amount": "10",
                            "category": "Еда",
                            "occurred_on": today.isoformat(),
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as error:
                    urlopen(bad_request)
                self.assertIn("Choose income or expense", error.exception.read().decode())

                budget_request = Request(
                    f"{base_url}/api/budgets",
                    data=json.dumps(
                        {
                            "month": month,
                            "category": "Еда",
                            "amount": "1200",
                            "cost_center_id": sales_id,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with urlopen(budget_request) as response:
                    self.assertEqual(json.loads(response.read()), {"saved": True})

                previous_budget_request = Request(
                    f"{base_url}/api/budgets",
                    data=json.dumps(
                        {
                            "month": previous_month,
                            "category": "Еда",
                            "amount": "300",
                            "cost_center_id": general_id,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with urlopen(previous_budget_request) as response:
                    self.assertEqual(json.loads(response.read()), {"saved": True})

                copy_budget_request = Request(
                    f"{base_url}/api/budgets/copy",
                    data=json.dumps({"month": month}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Language": "en"},
                    method="POST",
                )
                with urlopen(copy_budget_request) as response:
                    copied_budget = json.loads(response.read())
                self.assertEqual(
                    copied_budget,
                    {
                        "source_month": previous_month,
                        "target_month": month,
                        "copied": 1,
                        "skipped": 0,
                    },
                )

                with urlopen(f"{base_url}/api/dashboard?month={month}") as response:
                    dashboard = json.loads(response.read())
                sales_plan = next(
                    row
                    for row in dashboard["plan_fact"]
                    if row["cost_center"] == "Продажи"
                )
                self.assertEqual(sales_plan["plan"], 120_000)
                self.assertEqual(sales_plan["fact"], 130_075)
                self.assertEqual(sales_plan["overrun"], 10_075)
                general_plan = next(
                    row
                    for row in dashboard["plan_fact"]
                    if row["cost_center"] == "Общие"
                )
                self.assertEqual(general_plan["plan"], 30_000)
                daily = next(
                    row for row in dashboard["daily_flow"] if row["date"] == today.isoformat()
                )
                self.assertEqual(daily["expense"], 130_075)

                with urlopen(f"{base_url}/api/export.csv?month={month}&lang=en") as response:
                    export = response.read()
                self.assertTrue(export.startswith(b"\xef\xbb\xbf"))
                self.assertIn(b"Date,Type,Category,Cost center", export)
                self.assertIn(b"Sales", export)
                self.assertIn(b"1300.75", export)
                self.assertIn(b"updated lunch", export)

                with urlopen(f"{base_url}/api/export.xlsx?month={month}&lang=en") as response:
                    self.assertIn(
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        response.headers["Content-Type"],
                    )
                    self.assertIn(
                        f"qarzhy_report_{month}.xlsx",
                        response.headers["Content-Disposition"],
                    )
                    excel_export = response.read()
                with zipfile.ZipFile(io.BytesIO(excel_export)) as workbook:
                    self.assertIsNone(workbook.testzip())
                    workbook_xml = workbook.read("xl/workbook.xml")
                    summary_xml = workbook.read("xl/worksheets/sheet1.xml")
                    transactions_xml = workbook.read("xl/worksheets/sheet2.xml")
                    plan_fact_xml = workbook.read("xl/worksheets/sheet3.xml")
                self.assertIn(b"Summary", workbook_xml)
                self.assertIn(b"Transactions", workbook_xml)
                self.assertIn(b"Plan-Fact", workbook_xml)
                namespace = {
                    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
                }
                summary = ET.fromstring(summary_xml)
                self.assertEqual(
                    summary.find(".//x:c[@r='B7']/x:v", namespace).text,
                    "1300.75",
                )
                self.assertEqual(
                    summary.find(".//x:c[@r='B8']/x:v", namespace).text,
                    "-1300.75",
                )
                self.assertIn(b"updated lunch", transactions_xml)
                self.assertIn(b"Sales", transactions_xml)
                self.assertIn(b"1300.75", transactions_xml)
                self.assertIn(b"Sales", plan_fact_xml)
                self.assertIn(b"100.75", plan_fact_xml)

                with urlopen(f"{base_url}/api/backup") as response:
                    self.assertTrue(response.read().startswith(b"SQLite format 3"))

                delete_request = Request(
                    f"{base_url}/api/transactions/{transaction_id}",
                    headers={"X-Language": "en"},
                    method="DELETE",
                )
                with urlopen(delete_request) as response:
                    self.assertEqual(json.loads(response.read()), {"deleted": True})
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
