"""Protected portfolio management and performance endpoints."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.dependencies.auth import get_current_user, get_db
from app.schemas.portfolio import (
    PortfolioPerformancePoint,
    PortfolioPerformanceResponse,
    PortfolioSummaryResponse,
    TransactionCreateRequest,
    TransactionOut,
    TransactionUpdateRequest,
)
from app.services.market_service import market_service
from app.services.portfolio_service import (
    VALUATION_DISCLAIMER,
    ZERO,
    _to_dec,
    build_portfolio_summary,
    compute_holdings_from_transactions,
    serialize_transaction,
)

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


async def _get_or_create_default_portfolio(db: AsyncDatabase, user_id: str) -> Dict[str, Any]:
    portfolio = await db["portfolios"].find_one({"user_id": user_id})
    if portfolio is None:
        now = datetime.now(timezone.utc)
        doc = {"user_id": user_id, "name": "Main Portfolio", "created_at": now}
        res = await db["portfolios"].insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc
    return portfolio


async def _fetch_user_transactions(db: AsyncDatabase, user_id: str, portfolio_id: str) -> List[Dict[str, Any]]:
    cursor = db["transactions"].find(
        {"user_id": user_id, "portfolio_id": portfolio_id}
    ).sort("transaction_date", DESCENDING)
    return await cursor.to_list(length=500)


@router.get("", response_model=PortfolioSummaryResponse)
async def get_portfolio(
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Return user's portfolio valuation, holdings, and transaction history."""
    portfolio = await _get_or_create_default_portfolio(db, current_user["id"])
    portfolio_id = str(portfolio["_id"])
    transactions = await _fetch_user_transactions(db, current_user["id"], portfolio_id)

    totals, holdings = await build_portfolio_summary(portfolio, transactions)
    serialized_txs = [serialize_transaction(tx) for tx in transactions]

    return PortfolioSummaryResponse(
        **totals,
        holdings=holdings,
        transactions=serialized_txs,
    )


@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def add_transaction(
    payload: TransactionCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Add a buy or sell transaction to the user's portfolio."""
    portfolio = await _get_or_create_default_portfolio(db, current_user["id"])
    portfolio_id = str(portfolio["_id"])

    if payload.transaction_type == "sell":
        existing_txs = await _fetch_user_transactions(db, current_user["id"], portfolio_id)
        holdings = compute_holdings_from_transactions(existing_txs)
        held = holdings.get(payload.coin_id, {}).get("quantity", ZERO)
        if payload.quantity > held:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient {payload.coin_id} balance to sell. Currently held: {format(held.normalize(), 'f')}",
            )

    tx_date = payload.transaction_date
    if tx_date.tzinfo is None:
        tx_date = tx_date.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    doc = {
        "user_id": current_user["id"],
        "portfolio_id": portfolio_id,
        "coin_id": payload.coin_id,
        "transaction_type": payload.transaction_type,
        "quantity": str(payload.quantity),
        "price_per_coin": str(payload.price_per_coin),
        "fee": str(payload.fee),
        "transaction_date": tx_date,
        "notes": payload.notes,
        "created_at": now,
    }
    res = await db["transactions"].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_transaction(doc)


@router.put("/transactions/{transaction_id}", response_model=TransactionOut)
async def update_transaction(
    transaction_id: str,
    payload: TransactionUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Edit an existing portfolio transaction."""
    try:
        oid = ObjectId(transaction_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid transaction ID")

    existing = await db["transactions"].find_one({"_id": oid, "user_id": current_user["id"]})
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    updates: Dict[str, Any] = {}
    if payload.coin_id is not None:
        updates["coin_id"] = payload.coin_id
    if payload.transaction_type is not None:
        updates["transaction_type"] = payload.transaction_type
    if payload.quantity is not None:
        updates["quantity"] = str(payload.quantity)
    if payload.price_per_coin is not None:
        updates["price_per_coin"] = str(payload.price_per_coin)
    if payload.fee is not None:
        updates["fee"] = str(payload.fee)
    if payload.transaction_date is not None:
        tx_date = payload.transaction_date
        updates["transaction_date"] = tx_date if tx_date.tzinfo else tx_date.replace(tzinfo=timezone.utc)
    if payload.notes is not None:
        updates["notes"] = payload.notes

    if updates:
        await db["transactions"].update_one({"_id": oid}, {"$set": updates})
        existing.update(updates)

    return serialize_transaction(existing)


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Delete a portfolio transaction."""
    try:
        oid = ObjectId(transaction_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid transaction ID")

    res = await db["transactions"].delete_one({"_id": oid, "user_id": current_user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    return None


@router.get("/performance", response_model=PortfolioPerformanceResponse)
async def get_portfolio_performance(
    days: str = Query(default="30", pattern=r"^(7|30|90)$"),
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Calculate historical hypothetical portfolio value over time based on current holdings."""
    portfolio = await _get_or_create_default_portfolio(db, current_user["id"])
    transactions = await _fetch_user_transactions(db, current_user["id"], str(portfolio["_id"]))
    computed = compute_holdings_from_transactions(transactions)
    active = {cid: st["quantity"] for cid, st in computed.items() if st["quantity"] > ZERO}

    if not active:
        return PortfolioPerformanceResponse(
            days=days,
            valuation_disclaimer=VALUATION_DISCLAIMER,
            series=[],
        )

    # Limit to top 8 holdings to stay well within free-tier rate limits
    coin_ids = list(active.keys())[:8]
    charts: Dict[str, List[List[float]]] = {}
    for cid in coin_ids:
        try:
            res = await market_service.get_coin_market_chart(coin_id=cid, vs_currency="usd", days=days)
            charts[cid] = res["data"].get("prices") or []
        except Exception:
            continue

    if not charts:
        return PortfolioPerformanceResponse(
            days=days,
            valuation_disclaimer=VALUATION_DISCLAIMER,
            series=[],
        )

    # Align timestamps to the shortest series
    base_cid = next(iter(charts))
    base_series = charts[base_cid]
    series: List[PortfolioPerformancePoint] = []

    for idx, point in enumerate(base_series):
        ts_ms = int(point[0])
        total_val = ZERO
        for cid, prices in charts.items():
            if idx < len(prices):
                total_val += active[cid] * _to_dec(prices[idx][1])
        dt_str = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        series.append(
            PortfolioPerformancePoint(
                timestamp=ts_ms,
                date=dt_str,
                value_usd=str(total_val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            )
        )

    return PortfolioPerformanceResponse(
        days=days,
        valuation_disclaimer=VALUATION_DISCLAIMER,
        series=series,
    )
