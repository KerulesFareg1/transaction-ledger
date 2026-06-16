import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport

from ledger.account_service import create_app as create_account_app
from ledger.gateway import (
    AccountClient,
    AccountNotFound,
    AccountServiceUnavailable,
    CircuitBreaker,
    create_app as create_gateway_app,
)


def event(
    event_id="evt-001",
    account_id="acct-123",
    event_type="CREDIT",
    amount=150.0,
    timestamp="2026-05-15T14:02:11Z",
):
    return {
        "eventId": event_id,
        "accountId": account_id,
        "type": event_type,
        "amount": amount,
        "currency": "USD",
        "eventTimestamp": timestamp,
        "metadata": {"source": "pytest"},
    }


class RecordingAccountClient:
    def __init__(self, fail=False):
        self.fail = fail
        self.known_accounts = set()
        self.create_calls = []
        self.apply_calls = []
        self.balance_calls = []

    async def create_account(self, account, trace_id):
        self.create_calls.append((account.accountId, trace_id))
        self.known_accounts.add(account.accountId)
        return {
            "status": "created",
            "account": {
                "accountId": account.accountId,
                "currency": account.currency,
                "metadata": account.metadata,
            },
        }

    async def list_accounts(self, trace_id):
        if self.fail:
            raise AccountServiceUnavailable("simulated outage")
        return {
            "accounts": [
                {"accountId": account_id, "currency": "USD", "metadata": None}
                for account_id in sorted(self.known_accounts)
            ],
            "count": len(self.known_accounts),
        }

    async def apply_transaction(self, submitted_event, trace_id):
        self.apply_calls.append((submitted_event.eventId, trace_id))
        if self.fail:
            raise AccountServiceUnavailable("simulated outage")
        if self.known_accounts and submitted_event.accountId not in self.known_accounts:
            raise AccountNotFound("account does not exist")
        return {"status": "applied"}

    async def get_balance(self, account_id, trace_id):
        self.balance_calls.append((account_id, trace_id))
        if self.fail:
            raise AccountServiceUnavailable("simulated outage")
        return {"accountId": account_id, "balance": 0, "transactionCount": 0}


def test_validation_rejects_missing_invalid_type_and_non_positive_amount():
    gateway = create_gateway_app(account_client=RecordingAccountClient())

    with TestClient(gateway) as client:
        assert client.post("/events", json={}).status_code == 422
        assert client.post("/events", json=event(event_type="TRANSFER")).status_code == 422
        assert client.post("/events", json=event(amount=0)).status_code == 422


def test_idempotent_duplicate_submission_does_not_apply_twice():
    account_client = RecordingAccountClient()
    account_client.known_accounts.add("acct-123")
    gateway = create_gateway_app(account_client=account_client)

    with TestClient(gateway) as client:
        first = client.post("/events", json=event())
        second = client.post("/events", json=event())

    assert first.status_code == 201
    assert first.json()["status"] == "APPLIED"
    assert second.status_code == 200
    assert second.json()["eventId"] == "evt-001"
    assert len(account_client.apply_calls) == 1


def test_full_flow_handles_out_of_order_events_and_computes_balance():
    account_app = create_account_app()
    account_client = AccountClient(
        base_url="http://account-service",
        transport=ASGITransport(app=account_app),
    )
    gateway = create_gateway_app(account_client=account_client)

    later_debit = event("evt-002", event_type="DEBIT", amount=25, timestamp="2026-05-15T15:00:00Z")
    earlier_credit = event("evt-001", amount=150, timestamp="2026-05-15T14:00:00Z")

    with TestClient(gateway) as client:
        account = client.post(
            "/accounts",
            json={"accountId": "acct-123", "currency": "USD", "metadata": {"owner": "test"}},
        )
        assert client.post("/events", json=later_debit).status_code == 201
        assert client.post("/events", json=earlier_credit).status_code == 201

        listed = client.get("/events", params={"account": "acct-123"}).json()["events"]
        balance = client.get("/accounts/acct-123/balance").json()

    assert account.status_code == 201
    assert account.json()["status"] == "created"
    assert [item["eventId"] for item in listed] == ["evt-001", "evt-002"]
    assert balance["balance"] == 125
    assert balance["transactionCount"] == 2


def test_can_list_all_accounts_through_gateway():
    account_app = create_account_app()
    account_client = AccountClient(
        base_url="http://account-service",
        transport=ASGITransport(app=account_app),
    )
    gateway = create_gateway_app(account_client=account_client)

    with TestClient(gateway) as client:
        assert client.get("/accounts").json() == {"accounts": [], "count": 0}
        assert client.post("/accounts", json={"accountId": "acct-b", "currency": "USD"}).status_code == 201
        assert client.post(
            "/accounts",
            json={"accountId": "acct-a", "currency": "USD", "metadata": {"owner": "A"}},
        ).status_code == 201
        listed = client.get("/accounts")

    assert listed.status_code == 200
    assert listed.json() == {
        "accounts": [
            {"accountId": "acct-a", "currency": "USD", "metadata": {"owner": "A"}},
            {"accountId": "acct-b", "currency": "USD", "metadata": None},
        ],
        "count": 2,
    }


def test_event_for_missing_account_is_rejected_and_not_stored():
    account_app = create_account_app()
    account_client = AccountClient(
        base_url="http://account-service",
        transport=ASGITransport(app=account_app),
    )
    gateway = create_gateway_app(account_client=account_client)

    with TestClient(gateway) as client:
        rejected = client.post("/events", json=event("evt-missing", account_id="acct-missing"))
        stored = client.get("/events/evt-missing")
        listed = client.get("/events", params={"account": "acct-missing"})

    assert rejected.status_code == 404
    assert rejected.json()["detail"] == "account does not exist"
    assert stored.status_code == 404
    assert listed.json()["events"] == []


def test_gateway_degrades_gracefully_and_circuit_breaker_opens():
    account_client = RecordingAccountClient(fail=True)
    breaker = CircuitBreaker(failure_threshold=2, reset_timeout_seconds=60)
    gateway = create_gateway_app(account_client=account_client, circuit_breaker=breaker)

    with TestClient(gateway) as client:
        first = client.post("/events", json=event("evt-001"))
        second = client.post("/events", json=event("evt-002"))
        third = client.post("/events", json=event("evt-003"))
        stored = client.get("/events/evt-001")
        listed = client.get("/events", params={"account": "acct-123"})
        balance = client.get("/accounts/acct-123/balance")
        health = client.get("/health")

    assert first.status_code == 503
    assert second.status_code == 503
    assert third.status_code == 503
    assert "circuit breaker is open" in third.json()["detail"]
    assert len(account_client.apply_calls) == 2
    assert stored.status_code == 404
    assert listed.status_code == 200
    assert listed.json()["events"] == []
    assert balance.status_code == 503
    assert health.json()["circuitBreaker"]["state"] == "open"


def test_trace_id_is_propagated_to_account_service_and_returned_to_client():
    account_client = RecordingAccountClient()
    account_client.known_accounts.add("acct-123")
    gateway = create_gateway_app(account_client=account_client)

    with TestClient(gateway) as client:
        response = client.post("/events", json=event(), headers={"X-Trace-Id": "trace-test-123"})

    assert response.status_code == 201
    assert response.headers["X-Trace-Id"] == "trace-test-123"
    assert account_client.apply_calls == [("evt-001", "trace-test-123")]
