from __future__ import annotations

from fastapi import FastAPI, Request

from ledger.account_app.repository import TransactionRepository
from ledger.account_app.routes import router
from ledger.account_app.service import AccountService
from ledger.shared.logging import configure_logging
from ledger.shared.metrics import Metrics
from ledger.shared.middleware import trace_metrics_logging_middleware


def create_app() -> FastAPI:
    app = FastAPI(title="Account Service", version="1.0.0")
    app.state.metrics = Metrics()
    app.state.logger = configure_logging("account-service")
    app.state.transaction_repository = TransactionRepository()
    app.state.account_service = AccountService(
        app.state.transaction_repository,
        app.state.logger,
    )

    @app.middleware("http")
    async def trace_and_metrics(request: Request, call_next):
        return await trace_metrics_logging_middleware(
            request,
            call_next,
            metrics=app.state.metrics,
            logger=app.state.logger,
        )

    app.include_router(router)
    return app

