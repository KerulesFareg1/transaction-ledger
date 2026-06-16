from __future__ import annotations

import json
import sqlite3
from typing import Any

from ledger.shared.schemas import TransactionEvent, TransactionType
from ledger.shared.sqlite import SqliteStore


SCHEMA_SQL = """
CREATE TABLE accounts (
    account_id TEXT PRIMARY KEY,
    currency TEXT NOT NULL,
    metadata TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE transactions (
    event_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    type TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    metadata TEXT,
    received_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def transaction_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "eventId": row["event_id"],
        "accountId": row["account_id"],
        "type": row["type"],
        "amount": row["amount"],
        "currency": row["currency"],
        "eventTimestamp": row["event_timestamp"],
        "metadata": json.loads(row["metadata"]) if row["metadata"] else None,
    }


def account_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "accountId": row["account_id"],
        "currency": row["currency"],
        "metadata": json.loads(row["metadata"]) if row["metadata"] else None,
    }


class TransactionRepository:
    def __init__(self, store: SqliteStore | None = None) -> None:
        self.store = store or SqliteStore(SCHEMA_SQL)

    def health_check(self) -> str:
        return self.store.health_check()

    def find_account(self, account_id: str) -> dict[str, Any] | None:
        with self.store.lock:
            row = self.store.connection.execute(
                "SELECT * FROM accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
        return account_from_row(row) if row else None

    def list_accounts(self) -> list[dict[str, Any]]:
        with self.store.lock:
            rows = self.store.connection.execute(
                "SELECT * FROM accounts ORDER BY account_id ASC"
            ).fetchall()
        return [account_from_row(row) for row in rows]

    def create_account(self, account_id: str, currency: str, metadata: dict[str, Any] | None) -> dict[str, Any]:
        with self.store.lock:
            self.store.connection.execute(
                """
                INSERT INTO accounts (account_id, currency, metadata)
                VALUES (?, ?, ?)
                """,
                (
                    account_id,
                    currency,
                    json.dumps(metadata) if metadata is not None else None,
                ),
            )
            self.store.connection.commit()
        return {"accountId": account_id, "currency": currency, "metadata": metadata}

    def find_by_event_id(self, event_id: str) -> dict[str, Any] | None:
        with self.store.lock:
            row = self.store.connection.execute(
                "SELECT * FROM transactions WHERE event_id = ?", (event_id,)
            ).fetchone()
        return transaction_from_row(row) if row else None

    def insert(self, event: TransactionEvent) -> dict[str, Any]:
        payload = event.to_storage()
        with self.store.lock:
            self.store.connection.execute(
                """
                INSERT INTO transactions
                    (event_id, account_id, type, amount, currency, event_timestamp, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["eventId"],
                    payload["accountId"],
                    payload["type"],
                    payload["amount"],
                    payload["currency"],
                    payload["eventTimestamp"],
                    json.dumps(payload.get("metadata")) if payload.get("metadata") is not None else None,
                ),
            )
            self.store.connection.commit()
        return payload

    def account_balance(self, account_id: str) -> dict[str, Any]:
        with self.store.lock:
            row = self.store.connection.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN type = ? THEN amount ELSE -amount END), 0) AS balance,
                    COUNT(*) AS transaction_count
                FROM transactions
                WHERE account_id = ?
                """,
                (TransactionType.CREDIT.value, account_id),
            ).fetchone()
        return {
            "accountId": account_id,
            "balance": row["balance"],
            "transactionCount": row["transaction_count"],
        }

    def recent_transactions(self, account_id: str, limit: int = 10) -> list[dict[str, Any]]:
        with self.store.lock:
            rows = self.store.connection.execute(
                """
                SELECT * FROM transactions
                WHERE account_id = ?
                ORDER BY event_timestamp DESC
                LIMIT ?
                """,
                (account_id, limit),
            ).fetchall()
        return [transaction_from_row(row) for row in rows]
