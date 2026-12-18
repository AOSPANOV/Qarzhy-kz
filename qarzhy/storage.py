from __future__ import annotations

import sqlite3
from pathlib import Path

from qarzhy.domain import (
    CATEGORIES,
    DEFAULT_COST_CENTERS,
    INCOME_CATEGORIES,
    TransactionFactory,
    validate_month as _validate_month,
)
from qarzhy.repository import SQLiteRepository


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.create_function(
        "qarzhy_casefold",
        1,
        lambda value: value.casefold() if isinstance(value, str) else "",
        deterministic=True,
    )
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
            amount_tiyn INTEGER NOT NULL CHECK(amount_tiyn > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            occurred_on TEXT NOT NULL,
            original_amount_minor INTEGER NOT NULL DEFAULT 0,
            original_currency TEXT NOT NULL DEFAULT 'KZT',
            fx_rate TEXT NOT NULL DEFAULT '1',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS transactions_month
            ON transactions(occurred_on, kind);
        CREATE TABLE IF NOT EXISTS budgets (
            month TEXT NOT NULL,
            category TEXT NOT NULL,
            amount_tiyn INTEGER NOT NULL CHECK(amount_tiyn > 0),
            PRIMARY KEY (month, category)
        );
        """
    )
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS cost_centers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            )
            """
        )
        connection.executemany(
            "INSERT OR IGNORE INTO cost_centers(name) VALUES (?)",
            ((name,) for name in DEFAULT_COST_CENTERS),
        )
        general_center_id = connection.execute(
            "SELECT id FROM cost_centers WHERE name = ?",
            (DEFAULT_COST_CENTERS[0],),
        ).fetchone()["id"]

        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(transactions)")
        }
        if "cost_center_id" not in columns:
            connection.execute(
                """
                ALTER TABLE transactions
                ADD COLUMN cost_center_id INTEGER REFERENCES cost_centers(id)
                """
            )
        if "original_amount_minor" not in columns:
            connection.execute(
                """
                ALTER TABLE transactions
                ADD COLUMN original_amount_minor INTEGER NOT NULL DEFAULT 0
                """
            )
        if "original_currency" not in columns:
            connection.execute(
                """
                ALTER TABLE transactions
                ADD COLUMN original_currency TEXT NOT NULL DEFAULT 'KZT'
                """
            )
        if "fx_rate" not in columns:
            connection.execute(
                """
                ALTER TABLE transactions
                ADD COLUMN fx_rate TEXT NOT NULL DEFAULT '1'
                """
            )
        connection.execute(
            "UPDATE transactions SET cost_center_id = ? WHERE cost_center_id IS NULL",
            (general_center_id,),
        )
        connection.execute(
            """
            UPDATE transactions
            SET original_amount_minor = amount_tiyn
            WHERE original_amount_minor = 0
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS exchange_rates (
                currency TEXT PRIMARY KEY,
                kzt_per_unit TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            INSERT OR IGNORE INTO exchange_rates(currency, kzt_per_unit)
            VALUES ('KZT', '1')
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS import_fingerprints (
                fingerprint TEXT PRIMARY KEY,
                transaction_id INTEGER NOT NULL
                    REFERENCES transactions(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS budget_plans (
                month TEXT NOT NULL,
                category TEXT NOT NULL,
                cost_center_id INTEGER NOT NULL REFERENCES cost_centers(id),
                amount_tiyn INTEGER NOT NULL CHECK(amount_tiyn > 0),
                PRIMARY KEY (month, category, cost_center_id)
            )
            """
        )
        connection.execute(
            """
            INSERT OR IGNORE INTO budget_plans(month, category, cost_center_id, amount_tiyn)
            SELECT month, category, ?, amount_tiyn FROM budgets
            """,
            (general_center_id,),
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS operation_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE
                    CHECK(length(trim(name)) BETWEEN 1 AND 60),
                kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                category TEXT NOT NULL,
                original_amount_minor INTEGER NOT NULL CHECK(original_amount_minor > 0),
                original_currency TEXT NOT NULL DEFAULT 'KZT',
                fx_rate TEXT NOT NULL DEFAULT '1',
                cost_center_id INTEGER NOT NULL REFERENCES cost_centers(id),
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS operation_templates_name_casefold
            ON operation_templates(qarzhy_casefold(name))
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS transactions_center_month
            ON transactions(cost_center_id, occurred_on, kind, category)
            """
        )
        connection.execute("PRAGMA user_version = 3")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return connection


def validate_month(raw: str) -> str:
    return _validate_month(raw)


def validate_transaction(payload: object) -> tuple[str, int, str, str, str]:
    transaction = TransactionFactory().create(payload)
    return (
        transaction.kind,
        transaction.amount_tiyn,
        transaction.category,
        transaction.description,
        transaction.occurred_on,
    )


def add_transaction(connection: sqlite3.Connection, payload: object) -> int:
    return SQLiteRepository(connection).add_transaction(payload)


def set_budget(
    connection: sqlite3.Connection,
    month: str,
    category: str,
    raw_amount: object,
    cost_center_id: object = None,
) -> None:
    SQLiteRepository(connection).set_budget(
        month, category, raw_amount, cost_center_id
    )


def dashboard(connection: sqlite3.Connection, month: str) -> dict:
    return SQLiteRepository(connection).dashboard(month)
