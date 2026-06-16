# Event Ledger

Two independently runnable Python/FastAPI services for receiving financial transaction events and applying them to account balances.

## Architecture

- **Event Gateway API** (`ledger.gateway`) is public-facing. It validates event payloads, stores events in its own in-memory SQLite database, enforces idempotency by `eventId`, propagates trace IDs, and calls the Account Service over REST.
- **Account Service** (`ledger.account_service`) is internal. It stores applied transactions in its own separate in-memory SQLite database and computes balances as `CREDIT - DEBIT`.

The services do not share database connections, tables, or in-process state.

## Project Structure

```text
ledger/
  account_app/       Account Service app, routes, service, repository
  gateway_app/       Gateway app, routes, service, repository, HTTP client, resiliency
  shared/            Shared schemas, tracing, structured logging, metrics, SQLite helper
  account_service.py Compatibility entry point for Account Service
  gateway.py         Compatibility entry point for Gateway
  run_account.py     Local Account Service runner
  run_gateway.py     Local Gateway runner
tests/               Automated API and integration tests
```

Each service follows a thin-route pattern:

- `routes.py` handles HTTP request/response mapping.
- `service.py` owns business workflow.
- `repository.py` owns SQLite persistence.
- Gateway-only `client.py` owns REST calls to Account Service.
- Gateway-only `resiliency.py` owns circuit breaker state.

## API

Gateway:

- `POST /accounts`
- `GET /accounts`
- `POST /events`
- `GET /events/{id}`
- `GET /events?account={accountId}`
- `GET /accounts/{accountId}/balance`
- `GET /health`
- `GET /metrics`

Account Service:

- `POST /accounts`
- `GET /accounts`
- `POST /accounts/{accountId}/transactions`
- `GET /accounts/{accountId}/balance`
- `GET /accounts/{accountId}`
- `GET /health`
- `GET /metrics`

## Setup

Prerequisites:

- Python 3.12+
- Docker, if using Compose

Install locally:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

## Run Locally

Start the Account Service:

```bash
./.venv/bin/python -m ledger.run_account
```

Start the Gateway in another terminal:

```bash
ACCOUNT_SERVICE_URL=http://localhost:8001 ./.venv/bin/python -m ledger.run_gateway
```

The Gateway listens on `http://localhost:8000`; the Account Service listens on `http://localhost:8001`.

## Run With Docker Compose

```bash
docker compose up --build
```

## API Examples

Use the Gateway examples for normal client traffic. Account Service examples are included to document the internal contract between services.

### Gateway API

#### `POST /accounts`

Creates an account. Reposting the same `accountId` is idempotent and returns the existing account.

```bash
curl -i -X POST http://localhost:8000/accounts \
  -H 'Content-Type: application/json' \
  -H 'X-Trace-Id: demo-trace-000' \
  -d '{
    "accountId": "acct-123",
    "currency": "USD",
    "metadata": {"owner": "demo"}
  }'
```

Example response:

```json
{
  "status": "created",
  "account": {
    "accountId": "acct-123",
    "currency": "USD",
    "metadata": {
      "owner": "demo"
    }
  }
}
```

#### `GET /accounts`

Lists all accounts from the Account Service.

```bash
curl -i http://localhost:8000/accounts
```

Example response:

```json
{
  "accounts": [
    {
      "accountId": "acct-123",
      "currency": "USD",
      "metadata": {
        "owner": "demo"
      }
    }
  ],
  "count": 1
}
```

#### `POST /events`

Submits a transaction event. The account must already exist; otherwise the Gateway returns `404 Not Found` and does not store the event.

```bash
curl -i -X POST http://localhost:8000/events \
  -H 'Content-Type: application/json' \
  -H 'X-Trace-Id: demo-trace-001' \
  -d '{
    "eventId": "evt-001",
    "accountId": "acct-123",
    "type": "CREDIT",
    "amount": 150.00,
    "currency": "USD",
    "eventTimestamp": "2026-05-15T14:02:11Z",
    "metadata": {"source": "mainframe-batch", "batchId": "B-9042"}
  }'
```

Example response:

```json
{
  "eventId": "evt-001",
  "accountId": "acct-123",
  "type": "CREDIT",
  "amount": 150.0,
  "currency": "USD",
  "eventTimestamp": "2026-05-15T14:02:11Z",
  "metadata": {
    "source": "mainframe-batch",
    "batchId": "B-9042"
  },
  "status": "APPLIED"
}
```

#### `GET /events/{id}`

Retrieves a single event from the Gateway event store.

```bash
curl -i http://localhost:8000/events/evt-001
```

#### `GET /events?account={accountId}`

Lists events for an account, ordered by `eventTimestamp`.

```bash
curl -i 'http://localhost:8000/events?account=acct-123'
```

Example response:

```json
{
  "accountId": "acct-123",
  "events": [
    {
      "eventId": "evt-001",
      "accountId": "acct-123",
      "type": "CREDIT",
      "amount": 150.0,
      "currency": "USD",
      "eventTimestamp": "2026-05-15T14:02:11Z",
      "metadata": {
        "source": "mainframe-batch",
        "batchId": "B-9042"
      },
      "status": "APPLIED"
    }
  ]
}
```

#### `GET /accounts/{accountId}/balance`

Gets the current account balance through the Gateway.

```bash
curl -i http://localhost:8000/accounts/acct-123/balance
```

Example response:

```json
{
  "accountId": "acct-123",
  "balance": 150.0,
  "transactionCount": 1
}
```

#### `GET /health`

Checks Gateway health and circuit breaker status.

```bash
curl -i http://localhost:8000/health
```

Example response:

```json
{
  "status": "ok",
  "service": "event-gateway",
  "database": "ok",
  "circuitBreaker": {
    "state": "closed",
    "failureCount": 0,
    "failureThreshold": 3
  }
}
```

#### `GET /metrics`

Returns Gateway request/error counters and circuit breaker state.

```bash
curl -i http://localhost:8000/metrics
```

### Account Service API

#### `POST /accounts`

Internal endpoint used by the Gateway to create an account.

```bash
curl -i -X POST http://localhost:8001/accounts \
  -H 'Content-Type: application/json' \
  -H 'X-Trace-Id: internal-demo-000' \
  -d '{
    "accountId": "acct-123",
    "currency": "USD",
    "metadata": {"owner": "demo"}
  }'
```

#### `GET /accounts`

Internal endpoint used by the Gateway to list all accounts.

```bash
curl -i http://localhost:8001/accounts
```

#### `POST /accounts/{accountId}/transactions`

Internal endpoint used by the Gateway to apply a transaction to an existing account.

```bash
curl -i -X POST http://localhost:8001/accounts/acct-123/transactions \
  -H 'Content-Type: application/json' \
  -H 'X-Trace-Id: internal-demo-001' \
  -d '{
    "eventId": "evt-001",
    "accountId": "acct-123",
    "type": "CREDIT",
    "amount": 150.00,
    "currency": "USD",
    "eventTimestamp": "2026-05-15T14:02:11Z",
    "metadata": {"source": "mainframe-batch", "batchId": "B-9042"}
  }'
```

#### `GET /accounts/{accountId}/balance`

Internal account balance endpoint.

```bash
curl -i http://localhost:8001/accounts/acct-123/balance
```

#### `GET /accounts/{accountId}`

Gets account details and recent transactions.

```bash
curl -i http://localhost:8001/accounts/acct-123
```

Example response:

```json
{
  "accountId": "acct-123",
  "currency": "USD",
  "metadata": {
    "owner": "demo"
  },
  "balance": 150.0,
  "recentTransactions": [
    {
      "eventId": "evt-001",
      "accountId": "acct-123",
      "type": "CREDIT",
      "amount": 150.0,
      "currency": "USD",
      "eventTimestamp": "2026-05-15T14:02:11Z",
      "metadata": {
        "source": "mainframe-batch",
        "batchId": "B-9042"
      }
    }
  ]
}
```

#### `GET /health`

Checks Account Service health.

```bash
curl -i http://localhost:8001/health
```

#### `GET /metrics`

Returns Account Service request/error counters.

```bash
curl -i http://localhost:8001/metrics
```

## Tests

```bash
./.venv/bin/python -m pytest -q
```

The tests cover validation, idempotency, out-of-order listing, balance computation, graceful degradation, circuit breaker behavior, trace propagation, and a full Gateway to Account Service integration flow.

## Resiliency Pattern

The Gateway uses timeout + retry with exponential backoff and a circuit breaker for Account Service calls.

- Short timeouts prevent the Gateway from hanging on slow internal calls.
- Retries handle transient network or `5xx` failures without retrying indefinitely.
- The circuit breaker opens after repeated failures and returns `503 Service Unavailable` immediately until its reset window elapses.

When the Account Service is unavailable, `POST /accounts` and `POST /events` return `503`; event reads still work from the Gateway database for events already accepted. Events for unknown accounts return `404` and are not stored.

## Observability

Both services emit JSON logs containing `timestamp`, `level`, `service`, `traceId`, and request details. The Gateway creates a trace ID when the client does not provide `X-Trace-Id`; it forwards that same header to the Account Service.

Each service exposes `/metrics` with request and error counts by endpoint. Gateway metrics also include circuit breaker state.
