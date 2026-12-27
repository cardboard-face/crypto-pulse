"""Phase 1 tests: configuration, cache, providers (mocked), fallback, and health endpoint."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.main import create_app
from app.services.cache_service import CacheService
from app.services.coingecko import coingecko_provider
from app.services.coinpaprika import coinpaprika_provider
from app.services.market_service import MarketService
from app.utils.exceptions import RateLimitError


def test_settings_loaded():
    settings = get_settings()
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.cache_ttl_global > 0
    assert "http://localhost:5500" in settings.cors_origins_list


@pytest.mark.asyncio
async def test_cache_service_ttl_and_coalescing():
    cache = CacheService()
    calls = 0

    async def fetcher():
        nonlocal calls
        calls += 1
        return {"btc": 95000}

    val1, _, cached1 = await cache.get_or_set("test:key", 60, fetcher)
    val2, _, cached2 = await cache.get_or_set("test:key", 60, fetcher)

    assert val1 == {"btc": 95000}
    assert val2 == {"btc": 95000}
    assert cached1 is False
    assert cached2 is True
    assert calls == 1


@pytest.mark.asyncio
async def test_market_service_primary_and_fallback():
    service = MarketService()

    # Clear shared cache key before test
    from app.services.cache_service import cache_service
    cache_service.delete("market:global")

    mock_paprika_global = {
        "data": {
            "active_cryptocurrencies": 12000,
            "total_market_cap": {"usd": 3100000000000},
            "total_volume": {"usd": 110000000000},
            "market_cap_percentage": {"btc": 55.2},
            "market_cap_change_percentage_24h_usd": 1.8,
            "updated_at": 1700000000,
        }
    }

    with (
        patch.object(coingecko_provider, "get_global", new=AsyncMock(side_effect=RateLimitError("coingecko"))),
        patch.object(coinpaprika_provider, "get_global", new=AsyncMock(return_value=mock_paprika_global)),
    ):
        result = await service.get_global_market()
        assert result["meta"]["provider"] == "coinpaprika"
        assert result["meta"]["cached"] is False
        assert result["data"]["data"]["total_market_cap"]["usd"] == 3100000000000

        # Second call should come from cache
        cached_result = await service.get_global_market()
        assert cached_result["meta"]["cached"] is True
        assert cached_result["meta"]["is_delayed"] is True


@pytest.mark.asyncio
async def test_health_endpoint():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["providers"]["primary"] == "coingecko"
    assert body["providers"]["fallback"] == "coinpaprika"
    assert "cache" in body
