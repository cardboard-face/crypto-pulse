"""CoinGecko API v3 asynchronous client."""

import asyncio
import logging
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.utils.exceptions import ProviderError, RateLimitError, ResourceNotFoundError

logger = logging.getLogger(__name__)


class CoinGeckoProvider:
    """Asynchronous client for CoinGecko API v3 (Demo & Pro tiers)."""

    PROVIDER_NAME = "coingecko"

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            settings = get_settings()
            headers: Dict[str, str] = {"Accept": "application/json"}
            if settings.coingecko_api_key:
                header_name = (
                    "x-cg-pro-api-key" if settings.coingecko_is_pro else "x-cg-demo-api-key"
                )
                headers[header_name] = settings.coingecko_api_key

            self._client = httpx.AsyncClient(
                base_url=settings.coingecko_base_url.rstrip("/"),
                headers=headers,
                timeout=httpx.Timeout(settings.http_timeout_seconds),
            )
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTPX client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def _request(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Execute GET request with retry, timeout, and rate-limit handling."""
        settings = get_settings()
        client = self._get_client()
        max_attempts = max(1, settings.http_max_retries + 1)

        for attempt in range(1, max_attempts + 1):
            try:
                response = await client.get(path, params=params)
            except httpx.TimeoutException as exc:
                logger.warning("CoinGecko timeout on %s (attempt %d/%d)", path, attempt, max_attempts)
                if attempt == max_attempts:
                    raise ProviderError(self.PROVIDER_NAME, "Request timed out", status_code=504) from exc
                await asyncio.sleep(0.5 * attempt)
                continue
            except httpx.RequestError as exc:
                logger.warning("CoinGecko network error on %s: %s", path, exc)
                if attempt == max_attempts:
                    raise ProviderError(self.PROVIDER_NAME, f"Network error: {exc}", status_code=502) from exc
                await asyncio.sleep(0.5 * attempt)
                continue

            if response.status_code == 200:
                try:
                    return response.json()
                except ValueError as exc:
                    raise ProviderError(self.PROVIDER_NAME, "Invalid JSON response", status_code=502) from exc

            if response.status_code == 404:
                raise ResourceNotFoundError(f"CoinGecko resource not found: {path}")

            if response.status_code == 429:
                retry_after_raw = response.headers.get("Retry-After")
                retry_after = int(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else None
                logger.warning("CoinGecko rate limit hit on %s (Retry-After=%s)", path, retry_after)
                if attempt < max_attempts and (retry_after is None or retry_after <= 3):
                    await asyncio.sleep(retry_after or (1.5 * attempt))
                    continue
                raise RateLimitError(self.PROVIDER_NAME, retry_after=retry_after)

            if response.status_code in (401, 403):
                raise ProviderError(
                    self.PROVIDER_NAME,
                    f"Endpoint unavailable or unauthorized on current API plan (HTTP {response.status_code})",
                    status_code=response.status_code,
                )

            if response.status_code >= 500:
                logger.warning("CoinGecko server error %d on %s", response.status_code, path)
                if attempt < max_attempts:
                    await asyncio.sleep(0.5 * attempt)
                    continue
                raise ProviderError(
                    self.PROVIDER_NAME,
                    f"Upstream server error (HTTP {response.status_code})",
                    status_code=502,
                )

            raise ProviderError(
                self.PROVIDER_NAME,
                f"Unexpected HTTP {response.status_code}: {response.text[:200]}",
                status_code=502,
            )

        raise ProviderError(self.PROVIDER_NAME, "Exhausted request attempts", status_code=502)

    async def ping(self) -> Dict[str, Any]:
        """Check CoinGecko API availability."""
        return await self._request("/ping")

    async def get_global(self) -> Dict[str, Any]:
        """Fetch global cryptocurrency market statistics."""
        return await self._request("/global")

    async def get_coins_markets(
        self,
        vs_currency: str = "usd",
        ids: Optional[str] = None,
        category: Optional[str] = None,
        order: str = "market_cap_desc",
        per_page: int = 50,
        page: int = 1,
        sparkline: bool = True,
        price_change_percentage: str = "1h,24h,7d",
    ) -> List[Dict[str, Any]]:
        """Fetch paginated list of coins with market data."""
        params: Dict[str, Any] = {
            "vs_currency": vs_currency,
            "order": order,
            "per_page": per_page,
            "page": page,
            "sparkline": str(sparkline).lower(),
            "price_change_percentage": price_change_percentage,
        }
        if ids:
            params["ids"] = ids
        if category:
            params["category"] = category
        return await self._request("/coins/markets", params=params)

    async def get_coin_details(self, coin_id: str) -> Dict[str, Any]:
        """Fetch detailed metadata and market data for a specific coin."""
        params = {
            "localization": "false",
            "tickers": "false",
            "market_data": "true",
            "community_data": "true",
            "developer_data": "false",
            "sparkline": "true",
        }
        return await self._request(f"/coins/{coin_id}", params=params)

    async def get_coin_market_chart(
        self,
        coin_id: str,
        vs_currency: str = "usd",
        days: str = "7",
    ) -> Dict[str, Any]:
        """Fetch historical prices, market caps, and total volumes."""
        params = {"vs_currency": vs_currency, "days": days}
        return await self._request(f"/coins/{coin_id}/market_chart", params=params)

    async def get_coin_ohlc(
        self,
        coin_id: str,
        vs_currency: str = "usd",
        days: str = "7",
    ) -> List[List[float]]:
        """Fetch OHLC candlestick data [timestamp, open, high, low, close]."""
        params = {"vs_currency": vs_currency, "days": days}
        return await self._request(f"/coins/{coin_id}/ohlc", params=params)

    async def search_coins(self, query: str) -> Dict[str, Any]:
        """Search coins, categories, and exchanges by query string."""
        return await self._request("/search", params={"query": query})

    async def get_trending(self) -> Dict[str, Any]:
        """Fetch trending search coins, NFTs, and categories."""
        return await self._request("/search/trending")

    async def get_categories(self, order: str = "market_cap_desc") -> List[Dict[str, Any]]:
        """Fetch cryptocurrency categories with market metrics."""
        return await self._request("/coins/categories", params={"order": order})

    async def get_simple_price(
        self,
        ids: str,
        vs_currencies: str = "usd",
        include_24hr_change: bool = True,
    ) -> Dict[str, Any]:
        """Fetch lightweight current prices for comma-separated coin IDs."""
        params = {
            "ids": ids,
            "vs_currencies": vs_currencies,
            "include_24hr_change": str(include_24hr_change).lower(),
        }
        return await self._request("/simple/price", params=params)


coingecko_provider = CoinGeckoProvider()
