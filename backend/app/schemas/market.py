"""Pydantic v2 schemas for market and coin endpoints."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ResponseMeta(BaseModel):
    """Metadata attached to market data responses."""

    provider: str
    cached: bool
    last_updated: str
    is_delayed: bool
    note: Optional[str] = None


class PaginationMeta(BaseModel):
    """Pagination metadata for list endpoints."""

    page: int
    per_page: int
    total_returned: int
    has_next: bool


class GlobalMarketData(BaseModel):
    """Normalized global cryptocurrency market statistics."""

    active_cryptocurrencies: Optional[int] = None
    total_market_cap_usd: Optional[float] = None
    total_volume_24h_usd: Optional[float] = None
    market_cap_change_percentage_24h_usd: Optional[float] = None
    btc_dominance: Optional[float] = None
    eth_dominance: Optional[float] = None
    markets: Optional[int] = None
    provider_updated_at: Optional[Any] = None


class GlobalMarketResponse(BaseModel):
    """Response wrapper for global market stats."""

    data: GlobalMarketData
    meta: ResponseMeta


class CoinMarketItem(BaseModel):
    """Normalized cryptocurrency market listing item."""

    id: str
    symbol: str
    name: str
    image: Optional[str] = None
    current_price: Optional[float] = None
    market_cap: Optional[float] = None
    market_cap_rank: Optional[int] = None
    fully_diluted_valuation: Optional[float] = None
    total_volume: Optional[float] = None
    high_24h: Optional[float] = None
    low_24h: Optional[float] = None
    price_change_24h: Optional[float] = None
    price_change_percentage_1h: Optional[float] = None
    price_change_percentage_24h: Optional[float] = None
    price_change_percentage_7d: Optional[float] = None
    circulating_supply: Optional[float] = None
    total_supply: Optional[float] = None
    max_supply: Optional[float] = None
    ath: Optional[float] = None
    ath_change_percentage: Optional[float] = None
    ath_date: Optional[str] = None
    atl: Optional[float] = None
    atl_date: Optional[str] = None
    sparkline_7d: List[float] = Field(default_factory=list)


class MarketCoinsResponse(BaseModel):
    """Paginated cryptocurrency market listing response."""

    data: List[CoinMarketItem]
    pagination: PaginationMeta
    meta: ResponseMeta


class CoinListResponse(BaseModel):
    """Simple list response for gainers/losers."""

    data: List[CoinMarketItem]
    meta: ResponseMeta


class MarketChartResponse(BaseModel):
    """Historical price, market cap, and volume series."""

    coin_id: str
    vs_currency: str
    days: str
    prices: List[List[float]] = Field(default_factory=list)
    market_caps: List[List[float]] = Field(default_factory=list)
    total_volumes: List[List[float]] = Field(default_factory=list)
    meta: ResponseMeta


class OhlcResponse(BaseModel):
    """OHLC candlestick data response."""

    coin_id: str
    vs_currency: str
    days: str
    ohlc: List[List[float]] = Field(default_factory=list)
    meta: ResponseMeta


class CoinSearchResponse(BaseModel):
    """Cryptocurrency search results."""

    query: str
    coins: List[Dict[str, Any]] = Field(default_factory=list)
    meta: ResponseMeta
