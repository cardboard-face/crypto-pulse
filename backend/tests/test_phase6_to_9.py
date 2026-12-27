"""Tests for Auth, Watchlist, Portfolio (Decimal math), Price Alerts, and Authorization."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List
from unittest.mock import AsyncMock, patch

import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient
from pymongo.errors import DuplicateKeyError

from app.dependencies.auth import get_db
from app.main import create_app
from app.services.alert_service import evaluate_active_alerts
from app.services.market_service import market_service
from app.services.portfolio_service import compute_holdings_from_transactions


class FakeCursor:
    def __init__(self, docs: List[Dict[str, Any]]):
        self._docs = list(docs)

    def sort(self, field: str, direction: int):
        self._docs.sort(key=lambda d: d.get(field), reverse=(direction == -1))
        return self

    async def to_list(self, length: int = 100):
        return self._docs[:length]


class FakeInsertResult:
    def __init__(self, inserted_id: ObjectId):
        self.inserted_id = inserted_id


class FakeDeleteResult:
    def __init__(self, deleted_count: int):
        self.deleted_count = deleted_count


class FakeCollection:
    def __init__(self, unique_fields: List[str] | None = None):
        self.docs: List[Dict[str, Any]] = []
        self.unique_fields = unique_fields or []

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        for k, v in query.items():
            if k == "$or":
                if not any(self._matches(doc, sub) for sub in v):
                    return False
            elif doc.get(k) != v:
                return False
        return True

    async def find_one(self, query: Dict[str, Any]):
        for d in self.docs:
            if self._matches(d, query):
                return dict(d)
        return None

    def find(self, query: Dict[str, Any]):
        return FakeCursor([dict(d) for d in self.docs if self._matches(d, query)])

    async def insert_one(self, doc: Dict[str, Any]):
        for field in self.unique_fields:
            if field in doc and any(existing.get(field) == doc[field] for existing in self.docs):
                raise DuplicateKeyError(f"Duplicate key on {field}")
        stored = dict(doc)
        stored.setdefault("_id", ObjectId())
        self.docs.append(stored)
        return FakeInsertResult(stored["_id"])

    async def update_one(self, query: Dict[str, Any], update: Dict[str, Any], upsert: bool = False):
        target = None
        for d in self.docs:
            if self._matches(d, query):
                target = d
                break
        if target is None and upsert:
            target = dict(query)
            target.setdefault("_id", ObjectId())
            self.docs.append(target)
        if target is None:
            return
        if "$set" in update:
            target.update(update["$set"])
        if "$addToSet" in update:
            for k, v in update["$addToSet"].items():
                lst = target.setdefault(k, [])
                if isinstance(v, dict) and "$each" in v:
                    for item in v["$each"]:
                        if item not in lst:
                            lst.append(item)
                elif v not in lst:
                    lst.append(v)
        if "$pull" in update:
            for k, v in update["$pull"].items():
                if k in target and isinstance(target[k], list):
                    target[k] = [x for x in target[k] if x != v]

    async def delete_one(self, query: Dict[str, Any]):
        for idx, d in enumerate(self.docs):
            if self._matches(d, query):
                self.docs.pop(idx)
                return FakeDeleteResult(1)
        return FakeDeleteResult(0)


class FakeAsyncDatabase:
    def __init__(self):
        self._cols = {
            "users": FakeCollection(unique_fields=["email", "username"]),
            "watchlists": FakeCollection(unique_fields=["user_id"]),
            "portfolios": FakeCollection(),
            "transactions": FakeCollection(),
            "price_alerts": FakeCollection(),
        }

    def __getitem__(self, name: str) -> FakeCollection:
        return self._cols[name]


@pytest.fixture
def fake_db():
    return FakeAsyncDatabase()


@pytest.fixture
def app_with_fake_db(fake_db):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: fake_db
    return app


def test_decimal_portfolio_calculations():
    """Verify exact Decimal arithmetic for average buy price, cost basis, and realized P/L."""
    txs = [
        {
            "coin_id": "bitcoin",
            "transaction_type": "buy",
            "quantity": "0.1",
            "price_per_coin": "50000",
            "fee": "10",
            "transaction_date": datetime(2026, 1, 1, tzinfo=timezone.utc),
        },
        {
            "coin_id": "bitcoin",
            "transaction_type": "buy",
            "quantity": "0.2",
            "price_per_coin": "60000",
            "fee": "20",
            "transaction_date": datetime(2026, 2, 1, tzinfo=timezone.utc),
        },
        {
            "coin_id": "bitcoin",
            "transaction_type": "sell",
            "quantity": "0.15",
            "price_per_coin": "70000",
            "fee": "15",
            "transaction_date": datetime(2026, 3, 1, tzinfo=timezone.utc),
        },
    ]
    res = compute_holdings_from_transactions(txs)["bitcoin"]
    # Bought 0.3 BTC for (5000+10) + (12000+20) = 17030. Avg cost = 17030 / 0.3 = 56766.666...
    # Sold 0.15 BTC (half) -> cost removed = 8515, proceeds = 10500 - 15 = 10485 -> realized = +1970
    assert res["quantity"] == Decimal("0.15")
    assert res["cost_basis"] == Decimal("8515")
    assert res["realized_pnl"] == Decimal("1970")


@pytest.mark.asyncio
async def test_auth_watchlist_portfolio_and_alerts_flow(app_with_fake_db, fake_db):
    transport = ASGITransport(app=app_with_fake_db)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Protected endpoints reject unauthenticated requests
        unauth_res = await client.get("/api/v1/portfolio")
        assert unauth_res.status_code == 401

        # 2. Register user
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={"username": "satoshi", "email": "satoshi@example.com", "password": "StrongPassword123"},
        )
        assert reg_res.status_code == 201
        token = reg_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Duplicate registration returns 409
        dup_res = await client.post(
            "/api/v1/auth/register",
            json={"username": "satoshi", "email": "satoshi@example.com", "password": "StrongPassword123"},
        )
        assert dup_res.status_code == 409

        # 4. Login & /me
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "satoshi@example.com", "password": "StrongPassword123"},
        )
        assert login_res.status_code == 200
        me_res = await client.get("/api/v1/auth/me", headers=headers)
        assert me_res.status_code == 200
        assert me_res.json()["username"] == "satoshi"

        # 5. Watchlist add & remove
        await client.post("/api/v1/watchlist", json={"coin_id": "bitcoin"}, headers=headers)
        wl_res = await client.get("/api/v1/watchlist?include_market_data=false", headers=headers)
        assert wl_res.status_code == 200
        assert "bitcoin" in wl_res.json()["coin_ids"]
        await client.delete("/api/v1/watchlist/bitcoin", headers=headers)
        wl_after = await client.get("/api/v1/watchlist?include_market_data=false", headers=headers)
        assert wl_after.json()["coin_ids"] == []

        # 6. Portfolio transactions & oversell validation
        tx_res = await client.post(
            "/api/v1/portfolio/transactions",
            json={
                "coin_id": "bitcoin",
                "transaction_type": "buy",
                "quantity": "0.5",
                "price_per_coin": "80000",
                "fee": "10",
                "transaction_date": "2026-06-01T12:00:00Z",
            },
            headers=headers,
        )
        assert tx_res.status_code == 201
        tx_id = tx_res.json()["id"]

        oversell = await client.post(
            "/api/v1/portfolio/transactions",
            json={
                "coin_id": "bitcoin",
                "transaction_type": "sell",
                "quantity": "1.0",
                "price_per_coin": "90000",
                "fee": "0",
                "transaction_date": "2026-06-02T12:00:00Z",
            },
            headers=headers,
        )
        assert oversell.status_code == 400

        mock_markets = {
            "data": [
                {
                    "id": "bitcoin",
                    "name": "Bitcoin",
                    "symbol": "btc",
                    "image": "https://example.com/btc.png",
                    "current_price": 90000.0,
                    "price_change_percentage_24h": 2.5,
                }
            ],
            "meta": {"provider": "coingecko", "cached": False, "last_updated": datetime.now(timezone.utc).isoformat(), "is_delayed": False},
        }
        with patch.object(market_service, "get_coins_markets", new=AsyncMock(return_value=mock_markets)):
            port_res = await client.get("/api/v1/portfolio", headers=headers)
        assert port_res.status_code == 200
        port_body = port_res.json()
        assert port_body["total_invested"] == "40010.00"
        assert port_body["total_current_value"] == "45000.00"
        assert port_body["total_unrealized_pnl"] == "4990.00"

        del_tx = await client.delete(f"/api/v1/portfolio/transactions/{tx_id}", headers=headers)
        assert del_tx.status_code == 204

        # 7. Price alerts create + background evaluator
        alert_res = await client.post(
            "/api/v1/alerts",
            json={"coin_id": "bitcoin", "condition": "above", "target_value": 92000.0, "note": "Breakout"},
            headers=headers,
        )
        assert alert_res.status_code == 201
        alert_id = alert_res.json()["id"]

        with patch.object(
            market_service,
            "get_simple_prices",
            new=AsyncMock(return_value={"data": {"bitcoin": {"usd": 95000.0, "usd_24h_change": 3.1}}}),
        ):
            triggered = await evaluate_active_alerts(fake_db)
        assert triggered == 1

        alerts_list = await client.get("/api/v1/alerts", headers=headers)
        assert alerts_list.status_code == 200
        assert alerts_list.json()[0]["status"] == "triggered"
        assert alerts_list.json()[0]["triggered_price"] == 95000.0

        del_alert = await client.delete(f"/api/v1/alerts/{alert_id}", headers=headers)
        assert del_alert.status_code == 204
