from __future__ import annotations

import asyncio
from typing import Any

import httpx
from fastapi import HTTPException

from ledger.gateway_app.exceptions import AccountNotFound, AccountServiceUnavailable
from ledger.shared.schemas import AccountCreate, TransactionEvent
from ledger.shared.tracing import TRACE_HEADER


class AccountClient:
    def __init__(
        self,
        base_url: str = "http://localhost:8001",
        timeout_seconds: float = 2.0,
        max_retries: int = 2,
        backoff_seconds: float = 0.1,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout_seconds,
            transport=transport,
        )

    async def apply_transaction(
        self,
        event: TransactionEvent,
        trace_id: str,
        authorization: str,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.post(
                    f"/accounts/{event.accountId}/transactions",
                    json=event.to_storage(),
                    headers={TRACE_HEADER: trace_id, "Authorization": authorization},
                )
                if response.status_code >= 500:
                    raise AccountServiceUnavailable(f"account service returned {response.status_code}")
                if response.status_code == 404:
                    raise AccountNotFound("account does not exist")
                if response.status_code >= 400:
                    raise HTTPException(status_code=502, detail=response.json())
                return response.json()
            except AccountNotFound:
                raise
            except (httpx.TimeoutException, httpx.NetworkError, AccountServiceUnavailable) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(self.backoff_seconds * (2**attempt))
        raise AccountServiceUnavailable(str(last_error))

    async def create_account(
        self,
        account: AccountCreate,
        trace_id: str,
        authorization: str,
    ) -> dict[str, Any]:
        try:
            response = await self._client.post(
                "/accounts",
                json=account.model_dump(mode="json"),
                headers={TRACE_HEADER: trace_id, "Authorization": authorization},
            )
            if response.status_code >= 500:
                raise AccountServiceUnavailable(f"account service returned {response.status_code}")
            if response.status_code >= 400:
                raise HTTPException(status_code=502, detail=response.json())
            return response.json()
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise AccountServiceUnavailable(str(exc)) from exc

    async def list_accounts(self, trace_id: str, authorization: str) -> dict[str, Any]:
        try:
            response = await self._client.get(
                "/accounts",
                headers={TRACE_HEADER: trace_id, "Authorization": authorization},
            )
            if response.status_code >= 500:
                raise AccountServiceUnavailable(f"account service returned {response.status_code}")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise AccountServiceUnavailable(str(exc)) from exc

    async def get_balance(self, account_id: str, trace_id: str, authorization: str) -> dict[str, Any]:
        try:
            response = await self._client.get(
                f"/accounts/{account_id}/balance",
                headers={TRACE_HEADER: trace_id, "Authorization": authorization},
            )
            if response.status_code == 404:
                raise AccountNotFound("account does not exist")
            response.raise_for_status()
            return response.json()
        except AccountNotFound:
            raise
        except httpx.HTTPError as exc:
            raise AccountServiceUnavailable(str(exc)) from exc

    async def aclose(self) -> None:
        await self._client.aclose()
