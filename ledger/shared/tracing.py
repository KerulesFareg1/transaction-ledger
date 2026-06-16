from __future__ import annotations

from contextvars import ContextVar
from uuid import uuid4

from fastapi import Request


TRACE_HEADER = "X-Trace-Id"
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="-")


def current_trace_id() -> str:
    return trace_id_var.get()


def get_or_create_trace_id(request: Request) -> str:
    return request.headers.get(TRACE_HEADER) or uuid4().hex

