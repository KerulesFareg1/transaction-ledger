# Agent Guide

## Architecture

- This repo contains two independent FastAPI services under `ledger/`: public Gateway (`gateway_app/`) and internal Account Service (`account_app/`).
- `ledger/gateway.py` and `ledger/account_service.py` are compatibility entry points that expose `create_app()` and `app`; keep these imports stable because tests and runners use them.
- The Gateway owns accepted event records in its own in-memory SQLite store (`gateway_app/repository.py`). The Account Service owns accounts, applied transactions, and balances in a separate in-memory SQLite store (`account_app/repository.py`). Do not share database state across services.
- Normal client traffic goes to the Gateway on port `8000`. Gateway calls Account Service on port `8001` through `gateway_app/client.py` using `ACCOUNT_SERVICE_URL`.
- Accounts must be created before events. `POST /events` should return `404 "account does not exist"` and not store the event if Account Service rejects the account.

## Code Organization Patterns

- Follow the thin-route pattern already used in both apps:
  - `routes.py`: FastAPI request/response mapping and HTTP status translation.
  - `service.py`: business workflow and idempotency decisions.
  - `repository.py`: SQLite schema, queries, row-to-dict mapping.
  - Gateway-only `client.py`: REST calls to Account Service.
  - Gateway-only `resiliency.py`: circuit breaker behavior.
- Shared schemas, tracing, metrics, logging, and SQLite helper live in `ledger/shared/`.
- Use Pydantic models from `ledger/shared/schemas.py` for API payloads. Current models use camelCase fields (`accountId`, `eventId`, `eventTimestamp`) and forbid extra fields.
- Keep trace propagation intact: routes/services pass `current_trace_id()` to `AccountClient`, and `AccountClient` sends `X-Trace-Id`.
- JSON logs and request metrics are installed in each app through `trace_metrics_logging_middleware()` in `ledger/shared/middleware.py`.

## Data Flow Rules

- `POST /accounts` on Gateway proxies to Account Service; Account Service stores the account and returns `201 created` or `200 existing`.
- `POST /events` on Gateway first checks Gateway idempotency by `eventId`; if already `APPLIED`, return the stored event with `200`.
- New events are applied by calling `POST /accounts/{accountId}/transactions` on Account Service. Only after that succeeds does Gateway insert the event as `APPLIED`.
- Account Service enforces transaction idempotency by `event_id` and computes balance as `SUM(CREDIT amount, DEBIT -amount)`.
- Event listings are Gateway-local and ordered by `event_timestamp ASC, event_id ASC`.

## Developer Workflows

- Install dependencies: `python3 -m venv .venv && ./.venv/bin/python -m pip install -r requirements.txt`
- Run Account Service: `./.venv/bin/python -m ledger.run_account`
- Run Gateway: `ACCOUNT_SERVICE_URL=http://localhost:8001 ./.venv/bin/python -m ledger.run_gateway`
- Run both with Docker: `docker compose up --build`
- Run tests: `./.venv/bin/python -m pytest -q`
- Tests use `httpx.ASGITransport` for in-process Gateway -> Account Service integration; see `test_full_flow_handles_out_of_order_events_and_computes_balance`.

## Testing Conventions

- Add or update tests in `tests/test_event_ledger.py` for behavior changes spanning either service.
- For Gateway-only resiliency tests, use the local `RecordingAccountClient` fake instead of starting a server.
- For true service integration, create `account_app = create_account_app()`, pass `ASGITransport(app=account_app)` into `AccountClient`, then inject that client into `create_gateway_app()`.
- Keep tests explicit about status codes: duplicates return `200`, successful creates/posts return `201`, missing accounts return `404`, Account Service outages return `503`.

## Gotchas

- Route order matters for `/accounts` and `/accounts/{account_id}`; keep the collection route before path-parameter routes in both `routes.py` files.
- The databases are in-memory; restarting either service clears accounts/events/transactions.
- `GET /events...` should continue to work from Gateway data even when Account Service is down.
- Circuit breaker state is Gateway-local and exposed through Gateway `/health` and `/metrics`.
- Clean generated caches before finalizing changes if tests were run: `find ledger tests -type d -name __pycache__ -prune -exec rm -rf {} + && rm -rf .pytest_cache`.

