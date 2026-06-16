from __future__ import annotations

import sqlite3
import threading


class SqliteStore:
    def __init__(self, schema_sql: str) -> None:
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        self.connection.executescript(schema_sql)
        self.connection.commit()

    def health_check(self) -> str:
        try:
            self.connection.execute("SELECT 1").fetchone()
        except sqlite3.Error:
            return "error"
        return "ok"

