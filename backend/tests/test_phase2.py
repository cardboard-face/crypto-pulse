"""Phase 2 tests: Market and Coin REST API endpoints with mocked provider data."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.market_service import market_service
from app.utils.exceptions import RateLimitError, ResourceNotFoundError


def _meta(cached: bool = False):
    return {
        "provider": "coingecko",
        "cached": cached,
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "is_delayed": cached,
    }


SAMPLE_COINS = [
    {
        "id": "bitcoin",
        "symbol": "btc",
        "name": "Bitcoin",
        "image": "https://example.com/btc.png",
        "current_price": 95000.0,
        "market_cap": 1880000000000.0,
        "market_cap_rank": 1,
        "total_volume": 45000000000.0,
        "price_change_percentage_1h_in_currency": 0.4,
        "price_change_percentage_24h_in_currency": 2.5,
        "price_change_percentage_7d_in_currency": 6.1,
        "circulating_supply": 19780000.0,
        "sparkline_in_7d": {"price": [90000, 92000, 95000]},
    },
    {
        "id": "ethereum",
        "symbol": "eth",
        "name": "Ethereum",
        "image": "https://example.com/eth.png",
        "current_price": 3400.0,
        "market_cap": 410000000000.0,
        "market_cap_rank": 2,
        "total_volume": 21000000000.0,
        "price_change_percentage_1h_in_currency": -0.2,
        "price_change_percentage_24h_in_currency": -3.4,
        "price_change_percentage_7d_in_currency": -1.2,
        "circulating_supply": 120400000.0,
        "sparkline_in_7d": {"price": [3500, 3450, 3400]},
    },
    {
        "id": "solana",
        "symbol": "sol",
        "name": "Solana",
        "image": "https://example.com/sol.png",
        "current_price": 210.0,
        "market_cap": 100000000000.0,
        "market_cap_rank": 4,
        "total_volume": 6500000000.0,
        "price_change_percentage_1h_in_currency": 1.1,
        "price_change_percentage_24h_in_currency": 8.2,
        "price_change_percentage_7d_in_currency": 14.0,
        "circulating_supply": 475000000.0,
        "sparkline_in_7d": {"price": [185, 195, 210]},
    },
]


@pytest.mark.asyncio
async def test_market_global():
    app = create_app()
    mock_payload = {
        "data": {
            "data": {
                "active_cryptocurrencies": 15000,
                "total_market_cap": {"usd": 3250000000000.0},
                "total_volume": {"usd": 125000000000.0},
                "market_cap_percentage": {"btc": 57.8, "eth": 12.6},
                "market_cap_change_percentage_24h_usd": 1.45,
                "markets": 1100,
                "updated_at": 1735300000,
            }
        },
        "meta": _meta(),
    }
    with patch.object(market_service, "get_global_market", new=AsyncMock(return_value=mock_payload)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/market/global")

    assert res.status_code == 200
    body = res.json()
    assert body["data"]["total_market_cap_usd"] == 3250000000000.0
    assert body["data"]["btc_dominance"] == 57.8
    assert body["data"]["eth_dominance"] == 12.6


@pytest.mark.asyncio
async def test_market_coins_filtering_and_sorting():
    app = create_app()
    mock_payload = {"data": SAMPLE_COINS, "meta": _meta()}

    with patch.object(market_service, "get_coins_markets", new=AsyncMock(return_value=mock_payload)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/market/coins?trend=gainers&sort_by=change_24h&sort_dir=desc")

    assert res.status_code == 200
    body = res.json()
    assert len(body["data"]) == 2
    assert body["data"][0]["id"] == "solana"
    assert body["data"][1]["id"] == "bitcoin"


@pytest.mark.asyncio
async def test_market_gainers_and_losers():
    app = create_app()
    mock_payload = {"data": SAMPLE_COINS, "meta": _meta()}

    with patch.object(market_service, "get_coins_markets", new=AsyncMock(return_value=mock_payload)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            gainers_res = await client.get("/api/v1/market/gainers?limit=2")
            losers_res = await client.get("/api/v1/market/losers?limit=2")

    assert gainers_res.status_code == 200
    assert gainers_res.json()["data"][0]["id"] == "solana"
    assert losers_res.status_code == 200
    assert losers_res.json()["data"][0]["id"] == "ethereum"


@pytest.mark.asyncio
async def test_market_trending_and_categories():
    app = create_app()
    trending_payload = {
        "data": {
            "coins": [
                {
                    "item": {
                        "id": "solana",
                        "coin_id": 4128,
                        "name": "Solana",
                        "symbol": "SOL",
                        "market_cap_rank": 4,
                        "thumb": "https://example.com/sol.png",
                        "score": 0,
                        "data": {"price": 210.0, "price_change_percentage_24h": {"usd": 8.2}},
                    }
                }
            ],
            "categories": [],
        },
        "meta": _meta(),
    }
    categories_payload = {"data": [{"id": "layer-1", "name": "Layer 1 (L1)"}], "meta": _meta()}

    with (
        patch.object(market_service, "get_trending", new=AsyncMock(return_value=trending_payload)),
        patch.object(market_service, "get_categories", new=AsyncMock(return_value=categories_payload)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            t_res = await client.get("/api/v1/market/trending")
            c_res = await client.get("/api/v1/market/categories")

    assert t_res.status_code == 200
    assert t_res.json()["data"]["coins"][0]["symbol"] == "SOL"
    assert c_res.status_code == 200
    assert c_res.json()["data"][0]["id"] == "layer-1"


@pytest.mark.asyncio
async def test_coins_search_details_and_charts():
    app = create_app()
    search_payload = {
        "data": {"coins": [{"id": "bitcoin", "name": "Bitcoin", "symbol": "BTC", "market_cap_rank": 1}]},
        "meta": _meta(),
    }
    details_payload = {
        "data": {
            "id": "bitcoin",
            "symbol": "btc",
            "name": "Bitcoin",
            "image": {"large": "https://example.com/btc.png"},
            "market_cap_rank": 1,
            "description": {"en": "Peer-to-peer digital currency."},
            "links": {"homepage": ["https://bitcoin.org"], "blockchain_site": [], "twitter_screen_name": "bitcoin"},
            "market_data": {
                "current_price": {"usd": 95000.0},
                "market_cap": {"usd": 1880000000000.0},
                "total_volume": {"usd": 45000000000.0},
                "price_change_percentage_24h": 2.5,
                "circulating_supply": 19780000.0,
                "ath": {"usd": 108000.0},
            },
        },
        "meta": _meta(),
    }
    chart_payload = {
        "data": {"prices": [[1700000000000, 94000.0], [1700003600000, 95000.0]], "market_caps": [], "total_volumes": []},
        "meta": _meta(),
    }
    ohlc_payload = {"data": [[1700000000000, 94000, 95500, 93800, 95000]], "meta": _meta()}

    with (
        patch.object(market_service, "search_coins", new=AsyncMock(return_value=search_payload)),
        patch.object(market_service, "get_coin_details", new=AsyncMock(return_value=details_payload)),
        patch.object(market_service, "get_coin_market_chart", new=AsyncMock(return_value=chart_payload)),
        patch.object(market_service, "get_coin_ohlc", new=AsyncMock(return_value=ohlc_payload)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            s_res = await client.get("/api/v1/coins/search?q=btc")
            d_res = await client.get("/api/v1/coins/bitcoin")
            mc_res = await client.get("/api/v1/coins/bitcoin/market-chart?days=max")
            o_res = await client.get("/api/v1/coins/bitcoin/ohlc?days=7")

    assert s_res.status_code == 200
    assert s_res.json()["coins"][0]["id"] == "bitcoin"
    assert d_res.status_code == 200
    assert d_res.json()["data"]["market_data"]["current_price"] == 95000.0
    assert mc_res.status_code == 200
    assert len(mc_res.json()["prices"]) == 2
    assert "365 days" in (mc_res.json()["meta"]["note"] or "")
    assert o_res.status_code == 200
    assert len(o_res.json()["ohlc"]) == 1


@pytest.mark.asyncio
async def test_coin_error_handling():
    app = create_app()
    with patch.object(
        market_service,
        "get_coin_details",
        new=AsyncMock(side_effect=ResourceNotFoundError("Coin not found")),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/coins/nonexistent-coin-xyz")
    assert res.status_code == 404

    with patch.object(
        market_service,
        "get_global_market",
        new=AsyncMock(side_effect=RateLimitError("coingecko", retry_after=30)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/market/global")
    assert res.status_code == 429
