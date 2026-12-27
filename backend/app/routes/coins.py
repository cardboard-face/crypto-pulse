"""Cryptocurrency search, details, historical chart, and OHLC endpoints."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Query

from app.config import get_settings
from app.schemas.market import (
    CoinSearchResponse,
    MarketChartResponse,
    OhlcResponse,
    ResponseMeta,
)
from app.services.market_service import market_service

router = APIRouter(prefix="/coins", tags=["Coins"])

ALLOWED_OHLC_DAYS = {"1", "7", "14", "30", "90", "180", "365"}


@router.get("/search", response_model=CoinSearchResponse)
async def search_coins(
    q: str = Query(..., min_length=1, max_length=100, description="Search by coin name, symbol, or ID"),
):
    """Search cryptocurrencies by name, symbol, or CoinGecko ID."""
    result = await market_service.search_coins(q)
    raw_coins = result["data"].get("coins") or []
    coins = [
        {
            "id": c.get("id"),
            "name": c.get("name"),
            "symbol": (c.get("symbol") or "").upper(),
            "market_cap_rank": c.get("market_cap_rank"),
            "thumb": c.get("thumb"),
            "large": c.get("large"),
        }
        for c in raw_coins[:20]
    ]
    return CoinSearchResponse(
        query=q.strip(),
        coins=coins,
        meta=ResponseMeta(**result["meta"]),
    )


@router.get("/{coin_id}")
async def get_coin_details(coin_id: str):
    """Return detailed metadata and market statistics for a specific cryptocurrency."""
    result = await market_service.get_coin_details(coin_id.lower())
    raw: Dict[str, Any] = result["data"]
    market_data = raw.get("market_data") or {}
    links = raw.get("links") or {}
    image = raw.get("image") or {}
    sparkline = market_data.get("sparkline_7d") or {}

    homepage_list = [u for u in (links.get("homepage") or []) if u]
    explorer_list = [u for u in (links.get("blockchain_site") or []) if u]
    twitter_handle = links.get("twitter_screen_name")

    normalized = {
        "id": raw.get("id") or coin_id,
        "symbol": (raw.get("symbol") or "").upper(),
        "name": raw.get("name"),
        "image": image.get("large") or image.get("small") or image.get("thumb"),
        "market_cap_rank": raw.get("market_cap_rank"),
        "categories": raw.get("categories") or [],
        "description": (raw.get("description") or {}).get("en") or "",
        "links": {
            "homepage": homepage_list[0] if homepage_list else None,
            "explorers": explorer_list[:3],
            "twitter": f"https://x.com/{twitter_handle}" if twitter_handle else None,
            "subreddit": links.get("subreddit_url"),
            "github": ((links.get("repos_url") or {}).get("github") or [None])[0],
        },
        "market_data": {
            "current_price": (market_data.get("current_price") or {}).get("usd"),
            "market_cap": (market_data.get("market_cap") or {}).get("usd"),
            "fully_diluted_valuation": (market_data.get("fully_diluted_valuation") or {}).get("usd"),
            "total_volume": (market_data.get("total_volume") or {}).get("usd"),
            "high_24h": (market_data.get("high_24h") or {}).get("usd"),
            "low_24h": (market_data.get("low_24h") or {}).get("usd"),
            "price_change_24h": market_data.get("price_change_24h"),
            "price_change_percentage_1h": (
                market_data.get("price_change_percentage_1h_in_currency") or {}
            ).get("usd"),
            "price_change_percentage_24h": market_data.get("price_change_percentage_24h"),
            "price_change_percentage_7d": market_data.get("price_change_percentage_7d"),
            "price_change_percentage_30d": market_data.get("price_change_percentage_30d"),
            "price_change_percentage_1y": market_data.get("price_change_percentage_1y"),
            "circulating_supply": market_data.get("circulating_supply"),
            "total_supply": market_data.get("total_supply"),
            "max_supply": market_data.get("max_supply"),
            "ath": (market_data.get("ath") or {}).get("usd"),
            "ath_change_percentage": (market_data.get("ath_change_percentage") or {}).get("usd"),
            "ath_date": (market_data.get("ath_date") or {}).get("usd"),
            "atl": (market_data.get("atl") or {}).get("usd"),
            "atl_change_percentage": (market_data.get("atl_change_percentage") or {}).get("usd"),
            "atl_date": (market_data.get("atl_date") or {}).get("usd"),
            "sparkline_7d": sparkline.get("price") or [],
        },
    }

    return {"data": normalized, "meta": result["meta"]}


@router.get("/{coin_id}/market-chart", response_model=MarketChartResponse)
async def get_coin_market_chart(
    coin_id: str,
    vs_currency: str = Query(default="usd", min_length=2, max_length=10),
    days: str = Query(default="7", description="Timeframe: 1h, 1, 7, 30, 90, 365, or max"),
):
    """Return historical prices, market caps, and trading volumes for charting."""
    settings = get_settings()
    requested_days = days.strip().lower()
    note: Optional[str] = None

    # Map friendly timeframes
    if requested_days == "1h":
        provider_days = "1"
    elif requested_days in ("24h", "1d"):
        provider_days = "1"
    elif requested_days == "7d":
        provider_days = "7"
    elif requested_days == "30d":
        provider_days = "30"
    elif requested_days == "90d":
        provider_days = "90"
    elif requested_days in ("1y", "365d"):
        provider_days = "365"
    elif requested_days == "max" and not settings.coingecko_is_pro:
        provider_days = "365"
        note = "CoinGecko Demo/Free tier limits historical chart data to 365 days; displaying 365-day history."
    else:
        provider_days = requested_days

    result = await market_service.get_coin_market_chart(
        coin_id=coin_id.lower(),
        vs_currency=vs_currency.lower(),
        days=provider_days,
    )
    raw = result["data"]
    prices = raw.get("prices") or []
    market_caps = raw.get("market_caps") or []
    total_volumes = raw.get("total_volumes") or []

    # Slice to last ~1 hour if 1h was explicitly requested
    if requested_days == "1h" and prices:
        cutoff_ms = prices[-1][0] - (3600 * 1000)
        prices = [p for p in prices if p[0] >= cutoff_ms]
        market_caps = [m for m in market_caps if m[0] >= cutoff_ms]
        total_volumes = [v for v in total_volumes if v[0] >= cutoff_ms]

    meta_dict = dict(result["meta"])
    if note:
        meta_dict["note"] = note

    return MarketChartResponse(
        coin_id=coin_id.lower(),
        vs_currency=vs_currency.lower(),
        days=requested_days,
        prices=prices,
        market_caps=market_caps,
        total_volumes=total_volumes,
        meta=ResponseMeta(**meta_dict),
    )


@router.get("/{coin_id}/ohlc", response_model=OhlcResponse)
async def get_coin_ohlc(
    coin_id: str,
    vs_currency: str = Query(default="usd", min_length=2, max_length=10),
    days: str = Query(default="7", description="Allowed values: 1, 7, 14, 30, 90, 180, 365"),
):
    """Return OHLC candlestick data [timestamp, open, high, low, close]."""
    normalized_days = days.strip().lower()
    note: Optional[str] = None
    if normalized_days not in ALLOWED_OHLC_DAYS:
        normalized_days = "7"
        note = "Requested OHLC interval not supported by CoinGecko; defaulted to 7 days."

    result = await market_service.get_coin_ohlc(
        coin_id=coin_id.lower(),
        vs_currency=vs_currency.lower(),
        days=normalized_days,
    )
    meta_dict = dict(result["meta"])
    if note:
        meta_dict["note"] = note

    return OhlcResponse(
        coin_id=coin_id.lower(),
        vs_currency=vs_currency.lower(),
        days=normalized_days,
        ohlc=result["data"] if isinstance(result["data"], list) else [],
        meta=ResponseMeta(**meta_dict),
    )
