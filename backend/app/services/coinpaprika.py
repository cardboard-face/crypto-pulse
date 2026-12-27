"""CoinPaprika API v1 asynchronous fallback provider."""

import logging
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.utils.exceptions import ProviderError, RateLimitError, ResourceNotFoundError

logger = logging.getLogger(__name__)

# Common CoinGecko ID -> CoinPaprika ID mapping for seamless fallback
COINGECKO_TO_PAPRIKA_ID: Dict[str, str] = {
    "bitcoin": "btc-bitcoin",
    "ethereum": "eth-ethereum",
    "tether": "usdt-tether",
    "binancecoin": "bnb-binance-coin",
    "solana": "sol-solana",
    "ripple": "xrp-xrp",
    "usd-coin": "usdc-usd-coin",
    "cardano": "ada-cardano",
    "dogecoin": "doge-dogecoin",
    "tron": "trx-tron",
    "avalanche-2": "avax-avalanche",
    "chainlink": "link-chainlink",
    "polkadot": "dot-polkadot",
    "shiba-inu": "shib-shiba-inu",
    "litecoin": "ltc-litecoin",
}


class CoinPaprikaProvider:
    """Asynchronous fallback client for CoinPaprika API v1."""

    PROVIDER_NAME = "coinpaprika"

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            settings = get_settings()
            self._client = httpx.AsyncClient(
                base_url=settings.coinpaprika_base_url.rstrip("/"),
                headers={"Accept": "application/json"},
                timeout=httpx.Timeout(settings.http_timeout_seconds),
            )
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTPX client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def _request(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Execute GET request against CoinPaprika API."""
        client = self._get_client()
        try:
            response = await client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise ProviderError(self.PROVIDER_NAME, "Request timed out", status_code=504) from exc
        except httpx.RequestError as exc:
            raise ProviderError(self.PROVIDER_NAME, f"Network error: {exc}", status_code=502) from exc

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as exc:
                raise ProviderError(self.PROVIDER_NAME, "Invalid JSON response", status_code=502) from exc

        if response.status_code == 404:
            raise ResourceNotFoundError(f"CoinPaprika resource not found: {path}")
        if response.status_code == 429:
            raise RateLimitError(self.PROVIDER_NAME)

        raise ProviderError(
            self.PROVIDER_NAME,
            f"Unexpected HTTP {response.status_code}",
            status_code=502,
        )

    async def get_global(self) -> Dict[str, Any]:
        """Fetch global market data and normalize to CoinGecko-like structure."""
        raw = await self._request("/global")
        return {
            "data": {
                "active_cryptocurrencies": raw.get("cryptocurrencies_number"),
                "total_market_cap": {"usd": raw.get("market_cap_usd")},
                "total_volume": {"usd": raw.get("volume_24h_usd")},
                "market_cap_percentage": {
                    "btc": raw.get("bitcoin_dominance_percentage"),
                },
                "market_cap_change_percentage_24h_usd": raw.get("market_cap_change_24h"),
                "updated_at": raw.get("last_updated"),
            }
        }

    async def get_coins_markets(
        self,
        per_page: int = 50,
        page: int = 1,
    ) -> List[Dict[str, Any]]:
        """Fetch tickers and normalize to CoinGecko /coins/markets format."""
        raw_tickers = await self._request("/tickers")
        start = max(0, (page - 1) * per_page)
        end = start + per_page
        sliced = raw_tickers[start:end]

        normalized: List[Dict[str, Any]] = []
        for item in sliced:
            usd = (item.get("quotes") or {}).get("USD") or {}
            normalized.append(
                {
                    "id": item.get("id"),
                    "symbol": (item.get("symbol") or "").lower(),
                    "name": item.get("name"),
                    "image": f"https://static.coinpaprika.com/coin/{item.get('id')}/logo.png",
                    "current_price": usd.get("price"),
                    "market_cap": usd.get("market_cap"),
                    "market_cap_rank": item.get("rank"),
                    "total_volume": usd.get("volume_24h"),
                    "price_change_percentage_1h_in_currency": usd.get("percent_change_1h"),
                    "price_change_percentage_24h": usd.get("percent_change_24h"),
                    "price_change_percentage_24h_in_currency": usd.get("percent_change_24h"),
                    "price_change_percentage_7d_in_currency": usd.get("percent_change_7d"),
                    "circulating_supply": item.get("circulating_supply"),
                    "total_supply": item.get("total_supply"),
                    "max_supply": item.get("max_supply"),
                    "ath": usd.get("ath_price"),
                    "ath_date": usd.get("ath_date"),
                    "sparkline_in_7d": {"price": []},
                }
            )
        return normalized

    async def search_coins(self, query: str) -> Dict[str, Any]:
        """Search coins on CoinPaprika and normalize to CoinGecko /search format."""
        raw = await self._request("/search", params={"q": query, "c": "currencies", "limit": 20})
        coins = []
        for item in raw.get("currencies") or []:
            coin_id = item.get("id")
            coins.append(
                {
                    "id": coin_id,
                    "name": item.get("name"),
                    "symbol": item.get("symbol"),
                    "market_cap_rank": item.get("rank"),
                    "thumb": f"https://static.coinpaprika.com/coin/{coin_id}/logo.png",
                    "large": f"https://static.coinpaprika.com/coin/{coin_id}/logo.png",
                }
            )
        return {"coins": coins}

    async def get_coin_details(self, coin_id: str) -> Dict[str, Any]:
        """Fetch coin details from CoinPaprika using mapped or direct ID."""
        paprika_id = COINGECKO_TO_PAPRIKA_ID.get(coin_id, coin_id)
        meta = await self._request(f"/coins/{paprika_id}")
        ticker = await self._request(f"/tickers/{paprika_id}")
        usd = (ticker.get("quotes") or {}).get("USD") or {}
        links = meta.get("links") or {}
        return {
            "id": coin_id,
            "symbol": (meta.get("symbol") or "").lower(),
            "name": meta.get("name"),
            "description": {"en": meta.get("description") or ""},
            "image": {
                "large": meta.get("logo") or f"https://static.coinpaprika.com/coin/{paprika_id}/logo.png",
                "small": meta.get("logo") or f"https://static.coinpaprika.com/coin/{paprika_id}/logo.png",
            },
            "market_cap_rank": meta.get("rank"),
            "links": {
                "homepage": links.get("website") or [],
                "blockchain_site": links.get("explorer") or [],
                "subreddit_url": (links.get("reddit") or [None])[0],
            },
            "market_data": {
                "current_price": {"usd": usd.get("price")},
                "market_cap": {"usd": usd.get("market_cap")},
                "total_volume": {"usd": usd.get("volume_24h")},
                "price_change_percentage_24h": usd.get("percent_change_24h"),
                "price_change_percentage_7d": usd.get("percent_change_7d"),
                "price_change_percentage_30d": usd.get("percent_change_30d"),
                "price_change_percentage_1y": usd.get("percent_change_1y"),
                "circulating_supply": ticker.get("circulating_supply"),
                "total_supply": ticker.get("total_supply"),
                "max_supply": ticker.get("max_supply"),
                "ath": {"usd": usd.get("ath_price")},
                "ath_date": {"usd": usd.get("ath_date")},
            },
        }


coinpaprika_provider = CoinPaprikaProvider()
