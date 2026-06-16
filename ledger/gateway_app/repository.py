from __future__ import annotations

import json
import sqlite3
from typing import Any

from ledger.shared.schemas import EventStatus, TransactionEvent
from ledger.shared.sqlite import SqliteStore


SCHEMA_SQL = """
CREATE TABLE events (
    event_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    type TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    metadata TEXT,
    status TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def event_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "eventId": row["event_id"],
        "accountId": row["account_id"],
        "type": row["type"],
        "amount": row["amount"],
        "currency": row["currency"],
        "eventTimestamp": row["event_timestamp"],
        "metadata": json.loads(row["metadata"]) if row["metadata"] else None,
        "status": row["status"],
    }


class EventRepository:
    def __init__(self, store: SqliteStore | None = None) -> None:
        self.store = store or SqliteStore(SCHEMA_SQL)

    def health_check(self) -> str:
        return self.store.health_check()

    def find_by_id(self, event_id: str) -> dict[str, Any] | None:
        with self.store.lock:
            row = self.store.connection.execute(
                "SELECT * FROM events WHERE event_id = ?", (event_id,)
            ).fetchone()
        return event_from_row(row) if row else None

    def insert_pending(self, event: TransactionEvent) -> dict[str, Any]:
        payload = event.to_storage()
        with self.store.lock:
            self.store.connection.execute(
                """
                INSERT INTO events
                    (event_id, account_id, type, amount, currency, event_timestamp, metadata, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["eventId"],
                    payload["accountId"],
                    payload["type"],
                    payload["amount"],
                    payload["currency"],
                    payload["eventTimestamp"],
                    json.dumps(payload.get("metadata")) if payload.get("metadata") is not None else None,
                    EventStatus.PENDING.value,
                ),
            )
            self.store.connection.commit()
        return {**payload, "status": EventStatus.PENDING.value}

    def insert_applied(self, event: TransactionEvent) -> dict[str, Any]:
        payload = event.to_storage()
        with self.store.lock:
            self.store.connection.execute(
                """
                INSERT INTO events
                    (event_id, account_id, type, amount, currency, event_timestamp, metadata, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["eventId"],
                    payload["accountId"],
                    payload["type"],
                    payload["amount"],
                    payload["currency"],
                    payload["eventTimestamp"],
                    json.dumps(payload.get("metadata")) if payload.get("metadata") is not None else None,
                    EventStatus.APPLIED.value,
                ),
            )
            self.store.connection.commit()
            row = self.store.connection.execute(
                "SELECT * FROM events WHERE event_id = ?", (event.eventId,)
            ).fetchone()
        return event_from_row(row)

    def mark_applied(self, event_id: str) -> dict[str, Any]:
        with self.store.lock:
            self.store.connection.execute(
                "UPDATE events SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE event_id = ?",
                (EventStatus.APPLIED.value, event_id),
            )
            self.store.connection.commit()
            row = self.store.connection.execute(
                "SELECT * FROM events WHERE event_id = ?", (event_id,)
            ).fetchone()
        return event_from_row(row)

    def list_for_account(self, account_id: str) -> list[dict[str, Any]]:
        with self.store.lock:
            rows = self.store.connection.execute(
                """
                SELECT * FROM events
                WHERE account_id = ?
                ORDER BY event_timestamp ASC, event_id ASC
                """,
                (account_id,),
            ).fetchall()
        return [event_from_row(row) for row in rows]
