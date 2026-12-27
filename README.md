# CryptoPulse — Cryptocurrency Price Tracker & Market Intelligence Platform

A full-stack cryptocurrency market intelligence dashboard built with **FastAPI**, **PyMongo (Async)**, **MongoDB**, **Bootstrap 5**, **Chart.js**, and **Vanilla ES6+ JavaScript**, powered by live **CoinGecko API v3** data with **CoinPaprika** fallback and **Alternative.me** Fear & Greed sentiment.

---

## Features

- **Main Market Overview Dashboard:** Live global market cap, 24h volume, BTC/ETH dominance, tracked assets, BTC & ETH 7D charts, trending coins, top gainers/losers, recently viewed coins, and top 15 market table.
- **Cryptocurrency Market Table:** Paginated listings with 1h/24h/7d changes, 7D SVG sparklines, search, multi-column sorting, price/market-cap/trend filters, rows-per-page selector, and watchlist starring.
- **Individual Coin Details:** Live price, market cap, FDV, volume, circulating/total/max supply, ATH/ATL, official links, description, related coins, and interactive Chart.js Line/Area charts (`1h`, `24h`, `7d`, `30d`, `90d`, `1y`, `max`).
- **Watchlist:** Persists in `localStorage` for guests and syncs to MongoDB for authenticated users.
- **Trending & Categories:** Live CoinGecko trending search rankings (with provider notice) and category market metrics.
- **Portfolio Tracker:** Buy/sell transactions, edit/delete, **exact `Decimal` arithmetic** for average buy price, cost basis, unrealized P/L, realized P/L, allocation doughnut chart, and 30D historical valuation chart.
- **Price Alerts:** Target price (`above`/`below`) and 24h percentage-change alerts with a background async polling monitor and optional SMTP email notifications.
- **Market Analytics:** Top 10 market cap & volume comparison charts, top 10 gainers/losers, category performance, and live Crypto Fear & Greed Index (Alternative.me).
- **Theme Support:** Dark mode (default) and optional Light mode.

---

## Technology Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (ES6+ Modules), Bootstrap 5.3, Chart.js 4.4, Font Awesome 6.5
- **Backend:** Python 3.13, FastAPI, Pydantic v2, HTTPX, PyMongo `AsyncMongoClient`
- **Database:** MongoDB
- **External APIs:** CoinGecko API v3 (primary), CoinPaprika API v1 (fallback), Alternative.me Fear & Greed Index
- **Testing:** Pytest, `pytest-asyncio`, HTTPX `ASGITransport`

---

## Architecture

```text
crypto-tracker/
  backend/
    app/
      main.py              # FastAPI app, lifespan, CORS, static frontend mount
      config.py            # Pydantic v2 Settings from .env
      database.py          # PyMongo AsyncMongoClient + MongoDB index creation
      dependencies/auth.py # JWT Bearer authentication & DB dependency
      routes/              # auth, market, coins, watchlist, portfolio, alerts
      schemas/             # Pydantic v2 request/response models
      services/
        coingecko.py       # CoinGecko v3 async client (Demo/Pro header, retries, 429)
        coinpaprika.py     # CoinPaprika v1 fallback provider
        market_service.py  # Orchestrator + fallback + metadata wrapping
        cache_service.py   # Async TTL cache with per-key request coalescing
        portfolio_service.py # Decimal-precision portfolio accounting
        alert_service.py   # Background alert evaluator & optional SMTP
      utils/
        exceptions.py      # Structured AppError hierarchy
        security.py        # bcrypt hashing & JWT utilities
    tests/                 # Automated Pytest suite
    requirements.txt
    .env.example
  frontend/
    index.html             # Main Dashboard
    pages/                 # markets, coin, watchlist, trending, portfolio, alerts, analytics
    assets/
      css/styles.css       # Dark/Light themes, skeletons, responsive layout
      js/                  # Modular ES6+ API client, navbar, utils, page controllers
```

---

## Screenshots

> Add screenshots of your running instance here:
> - `docs/screenshots/dashboard.png` — Main Market Overview (Dark Mode)
> - `docs/screenshots/coin-details.png` — Individual Coin Interactive Chart
> - `docs/screenshots/portfolio.png` — Portfolio Tracker & Allocation

---

## Installation & Setup

### 1. Backend Setup

```bash
cd crypto-tracker/backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Environment Variables

Copy `.env.example` to `.env` and configure your values:

```bash
cp .env.example .env
```

Key variables in `backend/.env`:
- `MONGODB_URI`: MongoDB connection string (e.g., `mongodb://localhost:27017` or a MongoDB Atlas URI)
- `MONGODB_DB_NAME`: Database name (default `crypto_tracker`)
- `JWT_SECRET_KEY`: Strong random secret for signing JWT tokens
- `COINGECKO_API_KEY`: Your CoinGecko Demo (or Pro) API key
- `COINGECKO_IS_PRO`: `false` for Demo/Free tier, `true` for Pro tier
- `CACHE_TTL_*`: Configurable TTLs in seconds (`60` for global/markets, `300` for trending/charts/search, `1800` for coin details)
- `ALERT_POLL_INTERVAL_SECONDS`: Background alert check interval (default `60`)

### 3. MongoDB Setup

- **Local:** Install and start MongoDB Community Server on `mongodb://localhost:27017`.
- **Cloud:** Create a free M0 cluster on MongoDB Atlas and paste the connection string into `MONGODB_URI`.
- On startup, the backend automatically creates indexes on `users`, `watchlists`, `portfolios`, `transactions`, and `price_alerts`.
- *Note:* If MongoDB is offline, market data endpoints still function, while auth, watchlist sync, portfolio, and alerts return `503 Service Unavailable`.

### 4. CoinGecko API & Rate Limits

1. Sign up at [CoinGecko API](https://www.coingecko.com/en/api) to obtain a **Demo API key**.
2. Set `COINGECKO_API_KEY` in `backend/.env` (sent via the `x-cg-demo-api-key` header).
3. CoinGecko Demo tier allows ~30 calls/minute and up to 10,000 calls/month. CryptoPulse minimizes API calls using in-memory TTL caching and per-key request coalescing, and falls back to CoinPaprika when CoinGecko is rate-limited.

---

## Running the Application

Start the FastAPI backend (which also serves the frontend at `/`!):

```powershell
cd crypto-tracker/backend
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

- **Frontend:** Open `http://127.0.0.1:8000/`
- **Interactive API Docs (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/v1/health`

*(Alternatively, you can serve `frontend/` separately on port `5500` with `python -m http.server 5500`; `api.js` automatically targets `http://127.0.0.1:8000/api/v1`.)*

---

## API Endpoints (`/api/v1`)

| Category | Endpoints |
|---|---|
| **Health** | `GET /health` |
| **Auth** | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| **Market** | `GET /market/global`, `GET /market/coins`, `GET /market/trending`, `GET /market/gainers`, `GET /market/losers`, `GET /market/categories`, `GET /market/sentiment` |
| **Coins** | `GET /coins/search`, `GET /coins/{coin_id}`, `GET /coins/{coin_id}/market-chart`, `GET /coins/{coin_id}/ohlc` |
| **Watchlist** | `GET /watchlist`, `POST /watchlist`, `POST /watchlist/sync`, `DELETE /watchlist/{coin_id}` |
| **Portfolio** | `GET /portfolio`, `POST /portfolio/transactions`, `PUT /portfolio/transactions/{transaction_id}`, `DELETE /portfolio/transactions/{transaction_id}`, `GET /portfolio/performance` |
| **Alerts** | `GET /alerts`, `POST /alerts`, `PUT /alerts/{alert_id}`, `DELETE /alerts/{alert_id}` |

---

## Testing

All automated tests mock external API providers and MongoDB so they run deterministically offline:

```powershell
cd crypto-tracker/backend
.\.venv\Scripts\pytest -v
```

---

## Known Limitations

- **CoinGecko Demo Tier Historical Limit:** Historical `/market_chart` data on the CoinGecko Free/Demo tier is capped at **365 days**. Requesting `max` on the Demo tier automatically maps to `365` days with an explanatory `meta.note`.
- **Global Market Cap Historical Chart:** CoinGecko's `/global/market_cap_chart` endpoint requires a paid Pro plan; the dashboard displays BTC/ETH historical charts and live dominance breakdown instead.
- **Portfolio Valuations:** All portfolio valuations are hypothetical calculations from user-entered transactions and live market prices. This platform does not connect to any cryptocurrency exchange or wallet.
- **Cached Data:** Market responses include `meta.last_updated` and `meta.is_delayed` to clearly indicate when cached data is served.
