from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ledger.shared.auth import authenticate, require_authorization
from ledger.shared.schemas import AccountCreate, LoginRequest, TransactionEvent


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
    status_code, payload = request.app.state.account_service.create_account(account)
    response.status_code = status_code
    return payload


@router.get("/accounts")
async def list_accounts(request: Request, authorization: str = Depends(require_authorization)):
    return request.app.state.account_service.list_accounts()


@router.post("/accounts/{account_id}/transactions", status_code=201)
async def apply_transaction(
    account_id: str,
    event: TransactionEvent,
    request: Request,
    response: Response,
    authorization: str = Depends(require_authorization),
):
    status_code, payload = request.app.state.account_service.apply_transaction(account_id, event)
    response.status_code = status_code
    if status_code >= 400:
        raise HTTPException(status_code=status_code, detail=payload["detail"])
    return payload


@router.get("/accounts/{account_id}/balance")
async def get_balance(
    account_id: str,
    request: Request,
    authorization: str = Depends(require_authorization),
):
    payload = request.app.state.account_service.balance(account_id)
    if "detail" in payload:
        raise HTTPException(status_code=404, detail=payload["detail"])
    return payload


@router.get("/accounts/{account_id}")
async def get_account(
    account_id: str,
    request: Request,
    authorization: str = Depends(require_authorization),
):
    payload = request.app.state.account_service.account_details(account_id)
    if "detail" in payload:
        raise HTTPException(status_code=404, detail=payload["detail"])
    return payload


@router.get("/health")
async def health(request: Request):
    database = request.app.state.transaction_repository.health_check()
    return {
        "status": "ok" if database == "ok" else "degraded",
        "service": "account-service",
        "database": database,
    }


@router.get("/metrics")
async def metrics(request: Request):
    return request.app.state.metrics.snapshot()
