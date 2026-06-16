from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from ledger.gateway_app.client import AccountClient
from ledger.gateway_app.repository import EventRepository
from ledger.gateway_app.resiliency import CircuitBreaker
from ledger.gateway_app.routes import router
from ledger.gateway_app.service import EventGatewayService
from ledger.shared.logging import configure_logging
from ledger.shared.metrics import Metrics
from ledger.shared.middleware import trace_metrics_logging_middleware


def create_app(
    account_client: AccountClient | None = None,
    circuit_breaker: CircuitBreaker | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        if isinstance(app.state.account_client, AccountClient):
            await app.state.account_client.aclose()

    app = FastAPI(title="Event Gateway API", version="1.0.0", lifespan=lifespan)
    app.state.metrics = Metrics()
    app.state.logger = configure_logging("event-gateway")
    app.state.event_repository = EventRepository()
    app.state.account_client = account_client or AccountClient(
        base_url=os.getenv("ACCOUNT_SERVICE_URL", "http://localhost:8001")
    )
    app.state.circuit_breaker = circuit_breaker or CircuitBreaker()
    app.state.event_service = EventGatewayService(
        app.state.event_repository,
        app.state.account_client,
        app.state.circuit_breaker,
    )

    @app.middleware("http")
    async def trace_and_metrics(request: Request, call_next):
        return await trace_metrics_logging_middleware(
            request,
            call_next,
            metrics=app.state.metrics,
            logger=app.state.logger,
            echo_trace_header=True,
        )

    app.include_router(router)
    return app

