from __future__ import annotations

import threading
import time
from enum import Enum
from typing import Any

from ledger.gateway_app.exceptions import CircuitBreakerOpen


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, reset_timeout_seconds: float = 10.0) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout_seconds = reset_timeout_seconds
        self.failure_count = 0
        self.opened_at = 0.0
        self.state = CircuitState.CLOSED
        self._lock = threading.Lock()

    def before_call(self) -> None:
        with self._lock:
            if self.state != CircuitState.OPEN:
                return
            if time.monotonic() - self.opened_at >= self.reset_timeout_seconds:
                self.state = CircuitState.HALF_OPEN
                return
            raise CircuitBreakerOpen("account service circuit breaker is open")

    def record_success(self) -> None:
        with self._lock:
            self.failure_count = 0
            self.state = CircuitState.CLOSED
            self.opened_at = 0.0

    def record_failure(self) -> None:
        with self._lock:
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold:
                self.state = CircuitState.OPEN
                self.opened_at = time.monotonic()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self.state.value,
                "failureCount": self.failure_count,
                "failureThreshold": self.failure_threshold,
            }

