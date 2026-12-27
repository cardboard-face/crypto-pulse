"""Market overview, listings, trending, gainers/losers, and categories endpoints."""

from typing import Any, Dict, List, Literal, Optional

import httpx
from fastapi import APIRouter, Query

from app.schemas.market import (
    CoinListResponse,
    CoinMarketItem,
    GlobalMarketData,
    GlobalMarketResponse,
    MarketCoinsResponse,
    PaginationMeta,
    ResponseMeta,
)
from app.services.cache_service import cache_service
from app.services.market_service import market_service

router = APIRouter(prefix="/market", tags=["Market"])


def _normalize_market_item(raw: Dict[str, Any]) -> CoinMarketItem:
    """Normalize a raw coin market dictionary into CoinMarketItem."""
    sparkline = raw.get("sparkline_in_7d") or {}
    pct_24h = raw.get("price_change_percentage_24h_in_currency")
    if pct_24h is None:
        pct_24h = raw.get("price_change_percentage_24h")

    return CoinMarketItem(
        id=str(raw.get("id") or ""),
        symbol=str(raw.get("symbol") or "").upper(),
        name=str(raw.get("name") or ""),
        image=raw.get("image"),
        current_price=raw.get("current_price"),
        market_cap=raw.get("market_cap"),
        market_cap_rank=raw.get("market_cap_rank"),
        fully_diluted_valuation=raw.get("fully_diluted_valuation"),
        total_volume=raw.get("total_volume"),
        high_24h=raw.get("high_24h"),
        low_24h=raw.get("low_24h"),
        price_change_24h=raw.get("price_change_24h"),
        price_change_percentage_1h=raw.get("price_change_percentage_1h_in_currency"),
        price_change_percentage_24h=pct_24h,
        price_change_percentage_7d=raw.get("price_change_percentage_7d_in_currency"),
        circulating_supply=raw.get("circulating_supply"),
        total_supply=raw.get("total_supply"),
        max_supply=raw.get("max_supply"),
        ath=raw.get("ath"),
        ath_change_percentage=raw.get("ath_change_percentage"),
        ath_date=raw.get("ath_date"),
        atl=raw.get("atl"),
        atl_date=raw.get("atl_date"),
        sparkline_7d=sparkline.get("price") or [],
    )


@router.get("/global", response_model=GlobalMarketResponse)
async def get_global_market():
    """Return global cryptocurrency market capitalization, volume, and dominance."""
    result = await market_service.get_global_market()
    raw = result["data"].get("data") or {}
    mcap_pct = raw.get("market_cap_percentage") or {}

    data = GlobalMarketData(
        active_cryptocurrencies=raw.get("active_cryptocurrencies"),
        total_market_cap_usd=(raw.get("total_market_cap") or {}).get("usd"),
        total_volume_24h_usd=(raw.get("total_volume") or {}).get("usd"),
        market_cap_change_percentage_24h_usd=raw.get("market_cap_change_percentage_24h_usd"),
        btc_dominance=mcap_pct.get("btc"),
        eth_dominance=mcap_pct.get("eth"),
        markets=raw.get("markets"),
        provider_updated_at=raw.get("updated_at"),
    )
    return GlobalMarketResponse(data=data, meta=ResponseMeta(**result["meta"]))


@router.get("/coins", response_model=MarketCoinsResponse)
async def get_market_coins(
    vs_currency: str = Query(default="usd", min_length=2, max_length=10),
    page: int = Query(default=1, ge=1, le=250),
    per_page: int = Query(default=50, ge=1, le=250),
    order: str = Query(
        default="market_cap_desc",
        description="Provider sort order (market_cap_desc, market_cap_asc, volume_desc, volume_asc, id_asc)",
    ),
    sort_by: Optional[Literal["rank", "price", "market_cap", "change_24h", "change_7d", "volume"]] = Query(
        default=None
    ),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    ids: Optional[str] = Query(default=None, description="Comma-separated CoinGecko IDs"),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, description="Filter returned coins by name or symbol"),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    min_market_cap: Optional[float] = Query(default=None, ge=0),
    max_market_cap: Optional[float] = Query(default=None, ge=0),
    trend: Optional[Literal["gainers", "losers"]] = Query(default=None),
    sparkline: bool = Query(default=True),
):
    """Return paginated, filterable, and sortable cryptocurrency market listings."""
    has_local_filters = any(
        val is not None for val in (search, min_price, max_price, min_market_cap, max_market_cap, trend, sort_by)
    )

    # Fetch a broader page when local filters/sorts are applied so results remain meaningful
    fetch_page = 1 if has_local_filters else page
    fetch_per_page = 250 if (has_local_filters and not ids) else per_page

    result = await market_service.get_coins_markets(
        vs_currency=vs_currency.lower(),
        ids=ids,
        category=category,
        order=order,
        per_page=fetch_per_page,
        page=fetch_page,
        sparkline=sparkline,
    )

    items = [_normalize_market_item(raw) for raw in result["data"]]

    if search:
        q = search.strip().lower()
        items = [c for c in items if q in c.name.lower() or q in c.symbol.lower() or q in c.id.lower()]
    if min_price is not None:
        items = [c for c in items if c.current_price is not None and c.current_price >= min_price]
    if max_price is not None:
        items = [c for c in items if c.current_price is not None and c.current_price <= max_price]
    if min_market_cap is not None:
        items = [c for c in items if c.market_cap is not None and c.market_cap >= min_market_cap]
    if max_market_cap is not None:
        items = [c for c in items if c.market_cap is not None and c.market_cap <= max_market_cap]
    if trend == "gainers":
        items = [c for c in items if c.price_change_percentage_24h is not None and c.price_change_percentage_24h > 0]
    elif trend == "losers":
        items = [c for c in items if c.price_change_percentage_24h is not None and c.price_change_percentage_24h < 0]

    if sort_by is not None:
        reverse = sort_dir == "desc"
        key_map = {
            "rank": lambda c: c.market_cap_rank if c.market_cap_rank is not None else (999999 if not reverse else -1),
            "price": lambda c: c.current_price or 0.0,
            "market_cap": lambda c: c.market_cap or 0.0,
            "change_24h": lambda c: c.price_change_percentage_24h or 0.0,
            "change_7d": lambda c: c.price_change_percentage_7d or 0.0,
            "volume": lambda c: c.total_volume or 0.0,
        }
        items.sort(key=key_map[sort_by], reverse=reverse)

    if has_local_filters:
        start = (page - 1) * per_page
        end = start + per_page
        paged_items = items[start:end]
        has_next = len(items) > end
    else:
        paged_items = items
        has_next = len(items) == per_page

    return MarketCoinsResponse(
        data=paged_items,
        pagination=PaginationMeta(
            page=page,
            per_page=per_page,
            total_returned=len(paged_items),
            has_next=has_next,
        ),
        meta=ResponseMeta(**result["meta"]),
    )


async def _get_movers(gainers: bool, limit: int, vs_currency: str) -> CoinListResponse:
    """Shared helper for top gainers and top losers from top 250 coins."""
    result = await market_service.get_coins_markets(
        vs_currency=vs_currency.lower(),
        order="market_cap_desc",
        per_page=250,
        page=1,
        sparkline=False,
    )
    items = [
        _normalize_market_item(raw)
        for raw in result["data"]
        if raw.get("price_change_percentage_24h_in_currency") is not None
        or raw.get("price_change_percentage_24h") is not None
    ]
    items.sort(
        key=lambda c: c.price_change_percentage_24h or 0.0,
        reverse=gainers,
    )
    return CoinListResponse(
        data=items[:limit],
        meta=ResponseMeta(**result["meta"]),
    )


@router.get("/gainers", response_model=CoinListResponse)
async def get_top_gainers(
    limit: int = Query(default=10, ge=1, le=50),
    vs_currency: str = Query(default="usd", min_length=2, max_length=10),
):
    """Return top gaining cryptocurrencies by 24h percentage change (among top 250 by market cap)."""
    return await _get_movers(gainers=True, limit=limit, vs_currency=vs_currency)


@router.get("/losers", response_model=CoinListResponse)
async def get_top_losers(
    limit: int = Query(default=10, ge=1, le=50),
    vs_currency: str = Query(default="usd", min_length=2, max_length=10),
):
    """Return top losing cryptocurrencies by 24h percentage change (among top 250 by market cap)."""
    return await _get_movers(gainers=False, limit=limit, vs_currency=vs_currency)


@router.get("/trending")
async def get_trending_market():
    """Return trending coins, NFTs, and categories from CoinGecko."""
    result = await market_service.get_trending()
    raw = result["data"]
    coins = []
    for entry in raw.get("coins") or []:
        item = entry.get("item") or {}
        item_data = item.get("data") or {}
        coins.append(
            {
                "id": item.get("id"),
                "coin_id": item.get("coin_id"),
                "name": item.get("name"),
                "symbol": (item.get("symbol") or "").upper(),
                "market_cap_rank": item.get("market_cap_rank"),
                "thumb": item.get("thumb"),
                "small": item.get("small"),
                "large": item.get("large"),
                "score": item.get("score"),
                "price": item_data.get("price"),
                "price_change_percentage_24h": (item_data.get("price_change_percentage_24h") or {}).get("usd"),
                "market_cap": item_data.get("market_cap"),
                "total_volume": item_data.get("total_volume"),
                "sparkline": item_data.get("sparkline"),
            }
        )

    categories = []
    for cat in raw.get("categories") or []:
        cat_data = cat.get("data") or {}
        categories.append(
            {
                "id": cat.get("id"),
                "name": cat.get("name"),
                "market_cap_1h_change": cat.get("market_cap_1h_change"),
                "slug": cat.get("slug"),
                "coins_count": cat.get("coins_count"),
                "market_cap": cat_data.get("market_cap"),
                "total_volume": cat_data.get("total_volume"),
                "market_cap_change_percentage_24h": (
                    cat_data.get("market_cap_change_percentage_24h") or {}
                ).get("usd"),
            }
        )

    return {
        "data": {
            "coins": coins,
            "categories": categories,
            "provider_notice": "Trending rankings reflect CoinGecko search activity and update periodically.",
        },
        "meta": result["meta"],
    }


@router.get("/categories")
async def get_market_categories(
    order: str = Query(default="market_cap_desc"),
    limit: int = Query(default=30, ge=1, le=100),
):
    """Return cryptocurrency categories with market cap and 24h change."""
    result = await market_service.get_categories(order=order)
    categories = result["data"][:limit] if isinstance(result["data"], list) else []
    return {
        "data": categories,
        "meta": result["meta"],
    }


@router.get("/sentiment")
async def get_market_sentiment():
    """Return Crypto Fear & Greed Index from Alternative.me (never fabricated)."""
    async def _fetch_fng():
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get("https://api.alternative.me/fng/?limit=7")
            resp.raise_for_status()
            return resp.json()

    try:
        raw, stored_at, cached = await cache_service.get_or_set(
            key="market:sentiment:fng",
            ttl_seconds=600,
            fetcher=_fetch_fng,
        )
        entries = raw.get("data") or []
        latest = entries[0] if entries else None
        return {
            "data": {
                "available": latest is not None,
                "value": int(latest["value"]) if latest else None,
                "classification": latest.get("value_classification") if latest else None,
                "timestamp": latest.get("timestamp") if latest else None,
                "history": [
                    {
                        "value": int(e["value"]),
                        "classification": e.get("value_classification"),
                        "timestamp": e.get("timestamp"),
                    }
                    for e in entries
                ],
                "provider_attribution": "Alternative.me Crypto Fear & Greed Index",
            },
            "meta": {
                "provider": "alternative.me",
                "cached": cached,
                "last_updated": stored_at.isoformat(),
                "is_delayed": cached,
            },
        }
    except Exception as exc:
        return {
            "data": {
                "available": False,
                "value": None,
                "classification": None,
                "history": [],
                "provider_attribution": "Alternative.me Crypto Fear & Greed Index (currently unavailable)",
                "error": str(exc),
            },
            "meta": {
                "provider": "alternative.me",
                "cached": False,
                "last_updated": "",
                "is_delayed": False,
            },
        }
