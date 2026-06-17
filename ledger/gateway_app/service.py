from __future__ import annotations

from typing import Any

from ledger.gateway_app.client import AccountClient
from ledger.gateway_app.exceptions import AccountNotFound, AccountServiceUnavailable
from ledger.gateway_app.repository import EventRepository
from ledger.gateway_app.resiliency import CircuitBreaker
from ledger.shared.schemas import AccountCreate, EventStatus, TransactionEvent


class EventGatewayService:
    def __init__(
        self,
        repository: EventRepository,
        account_client: AccountClient,
        circuit_breaker: CircuitBreaker,
    ) -> None:
        self.repository = repository
        self.account_client = account_client
        self.circuit_breaker = circuit_breaker

    async def create_account(
        self,
        account: AccountCreate,
        trace_id: str,
        authorization: str,
    ) -> tuple[int, dict[str, Any]]:
        self.circuit_breaker.before_call()
        try:
            payload = await self.account_client.create_account(account, trace_id, authorization)
        except AccountServiceUnavailable:
            self.circuit_breaker.record_failure()
            raise

        self.circuit_breaker.record_success()
        return (200 if payload.get("status") == "existing" else 201), payload

    async def list_accounts(self, trace_id: str, authorization: str) -> dict[str, Any]:
        return await self.account_client.list_accounts(trace_id, authorization)

    async def submit_event(
        self,
        event: TransactionEvent,
        trace_id: str,
        authorization: str,
    ) -> tuple[int, dict[str, Any]]:
        existing = self.repository.find_by_id(event.eventId)
        if existing and existing["status"] == EventStatus.APPLIED.value:
            return 200, existing

        self.circuit_breaker.before_call()
        try:
            await self.account_client.apply_transaction(event, trace_id, authorization)
        except AccountNotFound:
            raise
        except AccountServiceUnavailable:
            self.circuit_breaker.record_failure()
            raise

        self.circuit_breaker.record_success()
        if existing:
            return 200, self.repository.mark_applied(event.eventId)
        return 201, self.repository.insert_applied(event)

    def get_event(self, event_id: str) -> dict[str, Any] | None:
        return self.repository.find_by_id(event_id)

    def list_events(self, account_id: str) -> list[dict[str, Any]]:
        return self.repository.list_for_account(account_id)

    async def balance(self, account_id: str, trace_id: str, authorization: str) -> dict[str, Any]:
        return await self.account_client.get_balance(account_id, trace_id, authorization)
