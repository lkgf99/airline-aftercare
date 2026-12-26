from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RequestPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reservation_id: str | None = None
    action: Literal["change", "cancel", "consult"] | None = None
    date: str | None = None
    cabin: Literal["basic_economy", "economy", "business"] | None = None
    reason: Literal["change_of_plan", "health", "weather", "airline_cancelled"] | None = None
    budget_minor: int | None = Field(default=None, ge=0)
    departure_after: str | None = None
    scope: Literal["all", "partial"] | None = None
    leg: Literal["outbound", "return"] | None = None


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=6000)
    conversation_id: str | None = None
    patch: RequestPatch | None = None


class QuoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reservation_id: str
    action: Literal["change", "cancel"]
    date: str | None = None
    cabin: Literal["basic_economy", "economy", "business"] | None = None
    reason: Literal["change_of_plan", "health", "weather", "airline_cancelled"] | None = None
    budget_minor: int | None = Field(default=None, ge=0)
    departure_after: str | None = None
    request_version: int = 1
    leg: Literal["outbound", "return"] = "outbound"


class ConfirmInput(BaseModel):
    offer_id: str
    fingerprint: str


class ExecuteInput(BaseModel):
    offer_id: str
    confirmation_id: str
    idempotency_key: str = Field(min_length=8, max_length=120)


class DemoLogin(BaseModel):
    user_id: Literal["alice", "bob"]
