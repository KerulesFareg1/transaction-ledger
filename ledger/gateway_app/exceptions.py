class AccountServiceUnavailable(Exception):
    """Raised when the internal Account Service cannot be reached."""


class AccountNotFound(Exception):
    """Raised when an account does not exist in the Account Service."""


class CircuitBreakerOpen(Exception):
    """Raised when the circuit breaker is open and calls should be skipped."""
