from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ledger.gateway_app.exceptions import AccountNotFound, AccountServiceUnavailable, CircuitBreakerOpen
from ledger.shared.auth import authenticate, require_authorization
from ledger.shared.schemas import AccountCreate, LoginRequest, TransactionEvent
from ledger.shared.tracing import current_trace_id


router = APIRouter()


@router.post("/login")
async def login(credentials: LoginRequest):
    return authenticate(credentials)


@router.post("/accounts", status_code=201)
async def create_account(
    account: AccountCreate,
    request: Request,
    response: Response,
    authorization: str = Depends(require_authorization),
):
    try:
        status_code, payload = await request.app.state.event_service.create_account(
            account,
            current_trace_id(),
            authorization,
        )
    except CircuitBreakerOpen as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AccountServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail="account service unavailable") from exc

    response.status_code = status_code
    return payload


@router.get("/accounts")
async def list_accounts(request: Request, authorization: str = Depends(require_authorization)):
    try:
        return await request.app.state.event_service.list_accounts(current_trace_id(), authorization)
    except AccountServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail="account service unavailable") from exc


@router.post("/events", status_code=201)
async def submit_event(
    event: TransactionEvent,
    request: Request,
    response: Response,
    authorization: str = Depends(require_authorization),
):
    try:
        status_code, payload = await request.app.state.event_service.submit_event(
            event,
            current_trace_id(),
            authorization,
        )
    except CircuitBreakerOpen as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AccountNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AccountServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail="account service unavailable") from exc

    response.status_code = status_code
    return payload


@router.get("/events/{event_id}")
async def get_event(
    event_id: str,
    request: Request,
    authorization: str = Depends(require_authorization),
):
    event = request.app.state.event_service.get_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="event not found")
    return event


@router.get("/events")
async def list_events(
    account: str,
    request: Request,
    authorization: str = Depends(require_authorization),
):
    return {
        "accountId": account,
        "events": request.app.state.event_service.list_events(account),
    }


@router.get("/accounts/{account_id}/balance")
async def balance(
    account_id: str,
    request: Request,
    authorization: str = Depends(require_authorization),
):
    try:
        return await request.app.state.event_service.balance(account_id, current_trace_id(), authorization)
    except AccountNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AccountServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail="account service unavailable") from exc


@router.get("/health")
async def health(request: Request):
    database = request.app.state.event_repository.health_check()
    return {
        "status": "ok" if database == "ok" else "degraded",
        "service": "event-gateway",
        "database": database,
        "circuitBreaker": request.app.state.circuit_breaker.snapshot(),
    }


@router.get("/metrics")
async def metrics(request: Request):
    snapshot = request.app.state.metrics.snapshot()
    snapshot["circuitBreaker"] = request.app.state.circuit_breaker.snapshot()
    return snapshot
