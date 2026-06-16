from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from ledger.shared.metrics import Metrics
from ledger.shared.tracing import TRACE_HEADER, get_or_create_trace_id, trace_id_var


async def trace_metrics_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
    *,
    metrics: Metrics,
    logger: logging.Logger,
    echo_trace_header: bool = False,
) -> Response:
    token = trace_id_var.set(get_or_create_trace_id(request))
    endpoint = request.url.path
    try:
        response = await call_next(request)
        if echo_trace_header:
            response.headers[TRACE_HEADER] = trace_id_var.get()
        return response
    finally:
        status_code = locals().get("response").status_code if "response" in locals() else 500
        metrics.record(endpoint, status_code)
        logger.info(
            "request handled",
            extra={
                "endpoint": endpoint,
                "method": request.method,
                "status_code": status_code,
            },
        )
        trace_id_var.reset(token)

