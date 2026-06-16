from __future__ import annotations

from threading import Lock
from typing import Any


class Metrics:
    def __init__(self) -> None:
        self._lock = Lock()
        self._request_count: dict[str, int] = {}
        self._error_count: dict[str, int] = {}

    def record(self, endpoint: str, status_code: int) -> None:
        with self._lock:
            self._request_count[endpoint] = self._request_count.get(endpoint, 0) + 1
            if status_code >= 400:
                self._error_count[endpoint] = self._error_count.get(endpoint, 0) + 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "requestCount": dict(sorted(self._request_count.items())),
                "errorCount": dict(sorted(self._error_count.items())),
            }

