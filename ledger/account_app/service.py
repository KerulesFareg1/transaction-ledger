from __future__ import annotations

import logging
from typing import Any

from ledger.account_app.repository import TransactionRepository
from ledger.shared.schemas import AccountCreate, TransactionEvent


class AccountService:
    def __init__(self, repository: TransactionRepository, logger: logging.Logger) -> None:
        self.repository = repository
        self.logger = logger

    def create_account(self, account: AccountCreate) -> tuple[int, dict[str, Any]]:
        existing = self.repository.find_account(account.accountId)
        if existing:
            return 200, {"status": "existing", "account": existing}

        created = self.repository.create_account(account.accountId, account.currency, account.metadata)
        self.logger.info("account created", extra={"account_id": account.accountId})
        return 201, {"status": "created", "account": created}

    def list_accounts(self) -> dict[str, Any]:
        accounts = self.repository.list_accounts()
        return {"accounts": accounts, "count": len(accounts)}

    def apply_transaction(self, account_id: str, event: TransactionEvent) -> tuple[int, dict[str, Any]]:
        if account_id != event.accountId:
            return 400, {"detail": "path accountId must match payload accountId"}

        if not self.repository.find_account(account_id):
            return 404, {"detail": "account does not exist"}

        existing = self.repository.find_by_event_id(event.eventId)
        if existing:
            self.logger.info(
                "duplicate transaction ignored",
                extra={"event_id": event.eventId, "account_id": event.accountId},
            )
            return 200, {"status": "duplicate", "transaction": existing}

        transaction = self.repository.insert(event)
        self.logger.info(
            "transaction applied",
            extra={"event_id": event.eventId, "account_id": event.accountId},
        )
        return 201, {"status": "applied", "transaction": transaction}

    def balance(self, account_id: str) -> dict[str, Any]:
        if not self.repository.find_account(account_id):
            return {"detail": "account does not exist"}
        return self.repository.account_balance(account_id)

    def account_details(self, account_id: str) -> dict[str, Any]:
        account = self.repository.find_account(account_id)
        if not account:
            return {"detail": "account does not exist"}
        balance = self.repository.account_balance(account_id)["balance"]
        return {
            "accountId": account_id,
            "currency": account["currency"],
            "metadata": account["metadata"],
            "balance": balance,
            "recentTransactions": self.repository.recent_transactions(account_id),
        }
