from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TransactionType(str, Enum):
    CREDIT = "CREDIT"
    DEBIT = "DEBIT"


class EventStatus(str, Enum):
    PENDING = "PENDING"
    APPLIED = "APPLIED"


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tokenType: str
    accessToken: str
    authorization: str
    expiresIn: int


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accountId: str = Field(min_length=1)
    currency: str = Field(min_length=1)
    metadata: dict[str, Any] | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.upper()
        if len(value) != 3:
            raise ValueError("currency must be a 3-letter code")
        return value


class TransactionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eventId: str = Field(min_length=1)
    accountId: str = Field(min_length=1)
    type: TransactionType
    amount: float = Field(gt=0)
    currency: str = Field(min_length=1)
    eventTimestamp: datetime
    metadata: dict[str, Any] | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.upper()
        if len(value) != 3:
            raise ValueError("currency must be a 3-letter code")
        return value

    def event_timestamp_iso(self) -> str:
        timestamp = self.eventTimestamp
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    def to_storage(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        payload["type"] = self.type.value
        payload["eventTimestamp"] = self.event_timestamp_iso()
        return payload
