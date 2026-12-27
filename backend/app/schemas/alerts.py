"""Pydantic v2 schemas for cryptocurrency price and percentage-change alerts."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


AlertCondition = Literal["above", "below", "pct_change_above", "pct_change_below"]
AlertStatus = Literal["active", "triggered", "paused"]


class AlertCreateRequest(BaseModel):
    """Create a new price or 24h percentage-change alert."""

    coin_id: str = Field(..., min_length=1, max_length=100)
    condition: AlertCondition
    target_value: float = Field(..., description="Target USD price or 24h percentage threshold")
    note: Optional[str] = Field(default=None, max_length=200)

    @field_validator("coin_id")
    @classmethod
    def normalize_coin_id(cls, v: str) -> str:
        return v.strip().lower()


class AlertUpdateRequest(BaseModel):
    """Update an existing alert."""

    condition: Optional[AlertCondition] = None
    target_value: Optional[float] = None
    status: Optional[AlertStatus] = None
    note: Optional[str] = Field(default=None, max_length=200)


class AlertOut(BaseModel):
    """Serialized price alert."""

    id: str
    coin_id: str
    condition: AlertCondition
    target_value: float
    status: AlertStatus
    note: Optional[str] = None
    triggered_price: Optional[float] = None
    triggered_at: Optional[datetime] = None
    created_at: datetime
