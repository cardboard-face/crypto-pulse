"""Pydantic v2 schemas for portfolio management and transactions."""

from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class TransactionCreateRequest(BaseModel):
    """Create a buy or sell cryptocurrency transaction."""

    coin_id: str = Field(..., min_length=1, max_length=100)
    transaction_type: Literal["buy", "sell"]
    quantity: Decimal = Field(..., gt=Decimal("0"))
    price_per_coin: Decimal = Field(..., ge=Decimal("0"))
    fee: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    transaction_date: datetime
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("coin_id")
    @classmethod
    def normalize_coin_id(cls, v: str) -> str:
        return v.strip().lower()


class TransactionUpdateRequest(BaseModel):
    """Update an existing transaction."""

    coin_id: Optional[str] = Field(default=None, min_length=1, max_length=100)
    transaction_type: Optional[Literal["buy", "sell"]] = None
    quantity: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    price_per_coin: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    fee: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    transaction_date: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("coin_id")
    @classmethod
    def normalize_coin_id(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().lower() if v else v


class TransactionOut(BaseModel):
    """Serialized transaction record."""

    id: str
    portfolio_id: str
    coin_id: str
    transaction_type: Literal["buy", "sell"]
    quantity: str
    price_per_coin: str
    fee: str
    total_cost: str
    transaction_date: datetime
    notes: Optional[str] = None
    created_at: datetime


class HoldingSummary(BaseModel):
    """Calculated holding summary for a single cryptocurrency using Decimal arithmetic."""

    coin_id: str
    name: str
    symbol: str
    image: Optional[str] = None
    quantity: str
    average_buy_price: str
    total_invested: str
    current_price: Optional[str] = None
    current_value: Optional[str] = None
    unrealized_pnl: Optional[str] = None
    unrealized_pnl_pct: Optional[str] = None
    realized_pnl: str
    allocation_pct: Optional[str] = None
    price_change_percentage_24h: Optional[float] = None


class PortfolioSummaryResponse(BaseModel):
    """Full portfolio valuation, holdings, and transaction history."""

    portfolio_id: str
    name: str
    valuation_disclaimer: str
    total_invested: str
    total_current_value: str
    total_unrealized_pnl: str
    total_unrealized_pnl_pct: str
    total_realized_pnl: str
    holdings: List[HoldingSummary] = Field(default_factory=list)
    transactions: List[TransactionOut] = Field(default_factory=list)
    last_updated: Optional[str] = None


class PortfolioPerformancePoint(BaseModel):
    """Single timestamped portfolio valuation point."""

    timestamp: int
    date: str
    value_usd: str


class PortfolioPerformanceResponse(BaseModel):
    """Portfolio historical valuation series."""

    days: str
    valuation_disclaimer: str
    series: List[PortfolioPerformancePoint] = Field(default_factory=list)
