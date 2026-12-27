"""Market data orchestrator with caching and multi-provider fallback."""

import logging
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict, Optional

from app.config import get_settings
from app.services.cache_service import cache_service
from app.services.coingecko import coingecko_provider
from app.services.coinpaprika import coinpaprika_provider
from app.utils.exceptions import ProviderError, ResourceNotFoundError

logger = logging.getLogger(__name__)


class MarketService:
    """Centralized service for fetching, caching, and falling back across market data providers."""

    def _wrap_response(
        self,
        data: Any,
        provider: str,
        last_updated: datetime,
        cached: bool,
    ) -> Dict[str, Any]:
        return {
            "data": data,
            "meta": {
                "provider": provider,
                "cached": cached,
                "last_updated": last_updated.isoformat(),
                "is_delayed": cached,
            },
        }

    async def _fetch_with_fallback(
        self,
        cache_key: str,
        ttl_seconds: int,
        primary_fn: Callable[[], Awaitable[Any]],
        fallback_fn: Optional[Callable[[], Awaitable[Any]]] = None,
    ) -> Dict[str, Any]:
        """Try primary provider (CoinGecko), fall back to CoinPaprika if available."""
        # Check cache first without invoking provider
        cached_entry = cache_service.get(cache_key)
        if cached_entry is not None:
            payload = cached_entry.value
            return self._wrap_response(
                data=payload["data"],
                provider=payload["provider"],
                last_updated=cached_entry.stored_at,
                cached=True,
            )

        async def _compute() -> Dict[str, Any]:
            try:
                data = await primary_fn()
                return {"data": data, "provider": coingecko_provider.PROVIDER_NAME}
            except ResourceNotFoundError:
                raise
            except ProviderError as primary_exc:
                if fallback_fn is None:
                    raise
                logger.warning(
                    "Primary provider failed for '%s' (%s); trying fallback provider",
                    cache_key,
                    primary_exc.message,
                )
                try:
                    data = await fallback_fn()
                    return {"data": data, "provider": coinpaprika_provider.PROVIDER_NAME}
                except Exception as fallback_exc:
                    logger.error(
                        "Fallback provider also failed for '%s': %s",
                        cache_key,
                        fallback_exc,
                    )
                    raise primary_exc from fallback_exc

        payload, stored_at, is_cached = await cache_service.get_or_set(
            key=cache_key,
            ttl_seconds=ttl_seconds,
            fetcher=_compute,
        )
        return self._wrap_response(
            data=payload["data"],
            provider=payload["provider"],
            last_updated=stored_at,
            cached=is_cached,
        )

    async def get_global_market(self) -> Dict[str, Any]:
        """Get global cryptocurrency market statistics."""
        settings = get_settings()
        return await self._fetch_with_fallback(
            cache_key="market:global",
            ttl_seconds=settings.cache_ttl_global,
            primary_fn=coingecko_provider.get_global,
            fallback_fn=coinpaprika_provider.get_global,
        )

    async def get_coins_markets(
        self,
        vs_currency: str = "usd",
        ids: Optional[str] = None,
        category: Optional[str] = None,
        order: str = "market_cap_desc",
        per_page: int = 50,
        page: int = 1,
        sparkline: bool = True,
    ) -> Dict[str, Any]:
        """Get paginated cryptocurrency market listings."""
        settings = get_settings()
        cache_key = f"market:coins:{vs_currency}:{ids or 'all'}:{category or 'none'}:{order}:{per_page}:{page}:{sparkline}"
        fallback = (
            (lambda: coinpaprika_provider.get_coins_markets(per_page=per_page, page=page))
            if vs_currency == "usd" and not ids and not category and order == "market_cap_desc"
            else None
        )
        return await self._fetch_with_fallback(
            cache_key=cache_key,
            ttl_seconds=settings.cache_ttl_markets,
            primary_fn=lambda: coingecko_provider.get_coins_markets(
                vs_currency=vs_currency,
                ids=ids,
                category=category,
                order=order,
                per_page=per_page,
                page=page,
                sparkline=sparkline,
            ),
            fallback_fn=fallback,
        )

    async def get_coin_details(self, coin_id: str) -> Dict[str, Any]:
        """Get detailed metadata and market statistics for a single coin."""
        settings = get_settings()
        return await self._fetch_with_fallback(
            cache_key=f"coin:details:{coin_id}",
            ttl_seconds=settings.cache_ttl_coin_details,
            primary_fn=lambda: coingecko_provider.get_coin_details(coin_id),
            fallback_fn=lambda: coinpaprika_provider.get_coin_details(coin_id),
        )

    async def get_coin_market_chart(
        self,
        coin_id: str,
        vs_currency: str = "usd",
        days: str = "7",
    ) -> Dict[str, Any]:
        """Get historical market chart data for a coin."""
        settings = get_settings()
        return await self._fetch_with_fallback(
            cache_key=f"coin:chart:{coin_id}:{vs_currency}:{days}",
            ttl_seconds=settings.cache_ttl_charts,
            primary_fn=lambda: coingecko_provider.get_coin_market_chart(
                coin_id=coin_id, vs_currency=vs_currency, days=days
            ),
        )

    async def get_coin_ohlc(
        self,
        coin_id: str,
        vs_currency: str = "usd",
        days: str = "7",
    ) -> Dict[str, Any]:
        """Get OHLC candlestick data for a coin."""
        settings = get_settings()
        return await self._fetch_with_fallback(
            cache_key=f"coin:ohlc:{coin_id}:{vs_currency}:{days}",
            ttl_seconds=settings.cache_ttl_charts,
            primary_fn=lambda: coingecko_provider.get_coin_ohlc(
                coin_id=coin_id, vs_currency=vs_currency, days=days
            ),
        )

    async def search_coins(self, query: str) -> Dict[str, Any]:
        """Search cryptocurrencies by name, symbol, or ID."""
        settings = get_settings()
        normalized_q = query.strip().lower()
        return await self._fetch_with_fallback(
            cache_key=f"coin:search:{normalized_q}",
            ttl_seconds=settings.cache_ttl_search,
            primary_fn=lambda: coingecko_provider.search_coins(normalized_q),
            fallback_fn=lambda: coinpaprika_provider.search_coins(normalized_q),
        )

    async def get_trending(self) -> Dict[str, Any]:
        """Get trending cryptocurrencies and categories."""
        settings = get_settings()
        return await self._fetch_with_fallback(
            cache_key="market:trending",
            ttl_seconds=settings.cache_ttl_trending,
            primary_fn=coingecko_provider.get_trending,
        )

    async def get_categories(self, order: str = "market_cap_desc") -> Dict[str, Any]:
        """Get cryptocurrency categories."""
        settings = get_settings()
        return await self._fetch_with_fallback(
            cache_key=f"market:categories:{order}",
            ttl_seconds=settings.cache_ttl_categories,
            primary_fn=lambda: coingecko_provider.get_categories(order=order),
        )

    async def get_simple_prices(self, ids: str, vs_currencies: str = "usd") -> Dict[str, Any]:
        """Get lightweight prices for a comma-separated list of coin IDs."""
        settings = get_settings()
        sorted_ids = ",".join(sorted({i.strip() for i in ids.split(",") if i.strip()}))
        return await self._fetch_with_fallback(
            cache_key=f"coin:simple:{sorted_ids}:{vs_currencies}",
            ttl_seconds=settings.cache_ttl_markets,
            primary_fn=lambda: coingecko_provider.get_simple_price(
                ids=sorted_ids, vs_currencies=vs_currencies
            ),
        )


market_service = MarketService()
