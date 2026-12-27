"""Protected user watchlist endpoints."""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, status
from pymongo.asynchronous.database import AsyncDatabase

from app.dependencies.auth import get_current_user, get_db
from app.routes.market import _normalize_market_item
from app.schemas.watchlist import WatchlistAddRequest, WatchlistResponse, WatchlistSyncRequest
from app.services.market_service import market_service

router = APIRouter(prefix="/watchlist", tags=["Watchlist"])


async def _enrich_watchlist(coin_ids: List[str]) -> List[dict]:
    """Fetch live market data for watchlisted coin IDs."""
    if not coin_ids:
        return []
    result = await market_service.get_coins_markets(
        vs_currency="usd",
        ids=",".join(coin_ids),
        per_page=min(250, max(10, len(coin_ids))),
        page=1,
        sparkline=True,
    )
    return [_normalize_market_item(raw).model_dump() for raw in result["data"]]


@router.get("", response_model=WatchlistResponse)
async def get_watchlist(
    include_market_data: bool = True,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Return the authenticated user's watchlist with optional live market data."""
    doc = await db["watchlists"].find_one({"user_id": current_user["id"]})
    coin_ids = doc.get("coin_ids", []) if doc else []
    updated_at = doc["updated_at"].isoformat() if doc and doc.get("updated_at") else None
    coins = await _enrich_watchlist(coin_ids) if include_market_data and coin_ids else []
    return WatchlistResponse(coin_ids=coin_ids, coins=coins, updated_at=updated_at)


@router.post("", response_model=WatchlistResponse, status_code=status.HTTP_200_OK)
async def add_to_watchlist(
    payload: WatchlistAddRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Add a cryptocurrency ID to the user's watchlist."""
    coin_id = payload.coin_id.strip().lower()
    now = datetime.now(timezone.utc)
    await db["watchlists"].update_one(
        {"user_id": current_user["id"]},
        {"$addToSet": {"coin_ids": coin_id}, "$set": {"updated_at": now}},
        upsert=True,
    )
    doc = await db["watchlists"].find_one({"user_id": current_user["id"]})
    coin_ids = doc.get("coin_ids", []) if doc else [coin_id]
    return WatchlistResponse(coin_ids=coin_ids, coins=[], updated_at=now.isoformat())


@router.post("/sync", response_model=WatchlistResponse)
async def sync_watchlist(
    payload: WatchlistSyncRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Merge guest watchlist IDs into the user's persisted MongoDB watchlist."""
    cleaned = [cid.strip().lower() for cid in payload.coin_ids if cid.strip()]
    now = datetime.now(timezone.utc)
    if cleaned:
        await db["watchlists"].update_one(
            {"user_id": current_user["id"]},
            {"$addToSet": {"coin_ids": {"$each": cleaned}}, "$set": {"updated_at": now}},
            upsert=True,
        )
    doc = await db["watchlists"].find_one({"user_id": current_user["id"]})
    coin_ids = doc.get("coin_ids", []) if doc else []
    return WatchlistResponse(coin_ids=coin_ids, coins=[], updated_at=now.isoformat())


@router.delete("/{coin_id}", response_model=WatchlistResponse)
async def remove_from_watchlist(
    coin_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Remove a cryptocurrency ID from the user's watchlist."""
    normalized = coin_id.strip().lower()
    now = datetime.now(timezone.utc)
    await db["watchlists"].update_one(
        {"user_id": current_user["id"]},
        {"$pull": {"coin_ids": normalized}, "$set": {"updated_at": now}},
    )
    doc = await db["watchlists"].find_one({"user_id": current_user["id"]})
    coin_ids = doc.get("coin_ids", []) if doc else []
    return WatchlistResponse(coin_ids=coin_ids, coins=[], updated_at=now.isoformat())
