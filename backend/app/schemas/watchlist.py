"""Pydantic v2 schemas for user watchlist."""

from typing import List, Optional

from pydantic import BaseModel, Field


class WatchlistAddRequest(BaseModel):
    """Add a coin to the user's watchlist."""

    coin_id: str = Field(..., min_length=1, max_length=100)


class WatchlistSyncRequest(BaseModel):
    """Merge guest localStorage coin IDs into user watchlist."""

    coin_ids: List[str] = Field(default_factory=list)


class WatchlistResponse(BaseModel):
    """Watchlist response with coin IDs and live market data."""

    coin_ids: List[str]
    coins: List[dict] = Field(default_factory=list)
    updated_at: Optional[str] = None
