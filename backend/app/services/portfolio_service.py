"""Portfolio calculation service using exact Decimal arithmetic."""

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from app.schemas.portfolio import HoldingSummary, TransactionOut
from app.services.market_service import market_service

ZERO = Decimal("0")
HUNDRED = Decimal("100")
USD_QUANT = Decimal("0.01")
QTY_QUANT = Decimal("0.00000001")

VALUATION_DISCLAIMER = (
    "Hypothetical portfolio valuation calculated from user-entered transactions and live market prices. "
    "This platform does not connect to or reflect actual exchange balances."
)


def _to_dec(value: Any) -> Decimal:
    """Safely convert numeric/string value to Decimal."""
    if isinstance(value, Decimal):
        return value
    if value is None:
        return ZERO
    return Decimal(str(value))


def _fmt_usd(value: Decimal) -> str:
    return str(value.quantize(USD_QUANT, rounding=ROUND_HALF_UP))


def _fmt_qty(value: Decimal) -> str:
    normalized = value.quantize(QTY_QUANT, rounding=ROUND_HALF_UP).normalize()
    # Avoid scientific notation like 1E+2
    return format(normalized, "f")


def compute_holdings_from_transactions(
    transactions: List[Dict[str, Any]],
) -> Dict[str, Dict[str, Decimal]]:
    """
    Compute per-coin quantity, cost basis, average buy price, and realized P/L
    using average-cost accounting and exact Decimal arithmetic.
    """
    sorted_txs = sorted(transactions, key=lambda t: t["transaction_date"])
    state: Dict[str, Dict[str, Decimal]] = defaultdict(
        lambda: {
            "quantity": ZERO,
            "cost_basis": ZERO,
            "realized_pnl": ZERO,
            "total_bought_qty": ZERO,
            "total_bought_cost": ZERO,
        }
    )

    for tx in sorted_txs:
        coin_id = tx["coin_id"]
        qty = _to_dec(tx["quantity"])
        price = _to_dec(tx["price_per_coin"])
        fee = _to_dec(tx.get("fee", "0"))
        tx_type = tx["transaction_type"]
        coin_state = state[coin_id]

        if tx_type == "buy":
            total_cost = (qty * price) + fee
            coin_state["quantity"] += qty
            coin_state["cost_basis"] += total_cost
            coin_state["total_bought_qty"] += qty
            coin_state["total_bought_cost"] += total_cost
        elif tx_type == "sell":
            held_qty = coin_state["quantity"]
            if held_qty > ZERO:
                sell_qty = min(qty, held_qty)
                avg_cost = coin_state["cost_basis"] / held_qty
                cost_removed = avg_cost * sell_qty
                proceeds = (sell_qty * price) - fee
                coin_state["realized_pnl"] += proceeds - cost_removed
                coin_state["quantity"] = held_qty - sell_qty
                coin_state["cost_basis"] = max(ZERO, coin_state["cost_basis"] - cost_removed)

    return state


def serialize_transaction(tx: Dict[str, Any]) -> TransactionOut:
    """Convert a MongoDB transaction document to TransactionOut."""
    qty = _to_dec(tx["quantity"])
    price = _to_dec(tx["price_per_coin"])
    fee = _to_dec(tx.get("fee", "0"))
    total_cost = (qty * price) + fee if tx["transaction_type"] == "buy" else (qty * price) - fee
    return TransactionOut(
        id=str(tx["_id"]),
        portfolio_id=tx["portfolio_id"],
        coin_id=tx["coin_id"],
        transaction_type=tx["transaction_type"],
        quantity=_fmt_qty(qty),
        price_per_coin=format(price.normalize(), "f"),
        fee=_fmt_usd(fee),
        total_cost=_fmt_usd(total_cost),
        transaction_date=tx["transaction_date"],
        notes=tx.get("notes"),
        created_at=tx["created_at"],
    )


async def build_portfolio_summary(
    portfolio: Dict[str, Any],
    transactions: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[HoldingSummary]]:
    """Build complete portfolio summary enriched with live market prices."""
    computed = compute_holdings_from_transactions(transactions)
    active_coin_ids = [cid for cid, st in computed.items() if st["quantity"] > ZERO]

    market_map: Dict[str, Dict[str, Any]] = {}
    last_updated: str | None = None
    if active_coin_ids:
        market_res = await market_service.get_coins_markets(
            vs_currency="usd",
            ids=",".join(active_coin_ids),
            per_page=min(250, max(10, len(active_coin_ids))),
            page=1,
            sparkline=False,
        )
        last_updated = market_res["meta"]["last_updated"]
        for item in market_res["data"]:
            market_map[item["id"]] = item

    total_invested = ZERO
    total_current_value = ZERO
    total_realized_pnl = ZERO
    prelim_holdings: List[Dict[str, Any]] = []

    for coin_id, st in computed.items():
        qty = st["quantity"]
        cost_basis = st["cost_basis"]
        realized_pnl = st["realized_pnl"]
        total_realized_pnl += realized_pnl

        if qty <= ZERO:
            continue

        avg_buy = cost_basis / qty
        total_invested += cost_basis
        mkt = market_map.get(coin_id, {})
        raw_price = mkt.get("current_price")

        current_price_dec = _to_dec(raw_price) if raw_price is not None else None
        current_value_dec = (qty * current_price_dec) if current_price_dec is not None else None
        if current_value_dec is not None:
            total_current_value += current_value_dec

        unrealized_pnl = (current_value_dec - cost_basis) if current_value_dec is not None else None
        unrealized_pct = (
            (unrealized_pnl / cost_basis) * HUNDRED
            if unrealized_pnl is not None and cost_basis > ZERO
            else ZERO if unrealized_pnl is not None else None
        )

        prelim_holdings.append(
            {
                "coin_id": coin_id,
                "name": mkt.get("name") or coin_id.replace("-", " ").title(),
                "symbol": (mkt.get("symbol") or coin_id[:5]).upper(),
                "image": mkt.get("image"),
                "quantity": qty,
                "avg_buy": avg_buy,
                "cost_basis": cost_basis,
                "current_price": current_price_dec,
                "current_value": current_value_dec,
                "unrealized_pnl": unrealized_pnl,
                "unrealized_pct": unrealized_pct,
                "realized_pnl": realized_pnl,
                "pct_24h": mkt.get("price_change_percentage_24h_in_currency")
                or mkt.get("price_change_percentage_24h"),
            }
        )

    holdings: List[HoldingSummary] = []
    for h in prelim_holdings:
        alloc = (
            (h["current_value"] / total_current_value) * HUNDRED
            if h["current_value"] is not None and total_current_value > ZERO
            else None
        )
        holdings.append(
            HoldingSummary(
                coin_id=h["coin_id"],
                name=h["name"],
                symbol=h["symbol"],
                image=h["image"],
                quantity=_fmt_qty(h["quantity"]),
                average_buy_price=format(h["avg_buy"].quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP), "f"),
                total_invested=_fmt_usd(h["cost_basis"]),
                current_price=(
                    format(h["current_price"].quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP), "f")
                    if h["current_price"] is not None
                    else None
                ),
                current_value=_fmt_usd(h["current_value"]) if h["current_value"] is not None else None,
                unrealized_pnl=_fmt_usd(h["unrealized_pnl"]) if h["unrealized_pnl"] is not None else None,
                unrealized_pnl_pct=(
                    _fmt_usd(h["unrealized_pct"]) if h["unrealized_pct"] is not None else None
                ),
                realized_pnl=_fmt_usd(h["realized_pnl"]),
                allocation_pct=_fmt_usd(alloc) if alloc is not None else None,
                price_change_percentage_24h=h["pct_24h"],
            )
        )

    holdings.sort(
        key=lambda x: _to_dec(x.current_value) if x.current_value is not None else ZERO,
        reverse=True,
    )

    total_unrealized = total_current_value - total_invested
    total_unrealized_pct = (
        (total_unrealized / total_invested) * HUNDRED if total_invested > ZERO else ZERO
    )

    totals = {
        "portfolio_id": str(portfolio["_id"]),
        "name": portfolio.get("name", "Main Portfolio"),
        "valuation_disclaimer": VALUATION_DISCLAIMER,
        "total_invested": _fmt_usd(total_invested),
        "total_current_value": _fmt_usd(total_current_value),
        "total_unrealized_pnl": _fmt_usd(total_unrealized),
        "total_unrealized_pnl_pct": _fmt_usd(total_unrealized_pct),
        "total_realized_pnl": _fmt_usd(total_realized_pnl),
        "last_updated": last_updated or datetime.now(timezone.utc).isoformat(),
    }
    return totals, holdings
