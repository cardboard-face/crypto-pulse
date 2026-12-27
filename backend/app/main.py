"""FastAPI application entrypoint for CryptoPulse Market Intelligence."""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import db_manager
from app.routes import alerts as alerts_routes
from app.routes import auth as auth_routes
from app.routes import coins as coins_routes
from app.routes import market as market_routes
from app.routes import portfolio as portfolio_routes
from app.routes import watchlist as watchlist_routes
from app.services.alert_service import alert_monitor
from app.services.cache_service import cache_service
from app.services.coingecko import coingecko_provider
from app.services.coinpaprika import coinpaprika_provider
from app.utils.exceptions import AppError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage startup and shutdown of database, alert monitor, and HTTP clients."""
    logger.info("Starting %s", get_settings().app_name)
    await db_manager.connect()
    alert_monitor.start()
    yield
    await alert_monitor.stop()
    await coingecko_provider.close()
    await coinpaprika_provider.close()
    await db_manager.close()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    """Application factory."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Cryptocurrency Price Tracker & Market Intelligence REST API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.__class__.__name__,
                "message": exc.message,
                "detail": exc.detail,
            },
        )

    @app.get(f"{settings.api_v1_prefix}/health", tags=["Health"])
    async def health_check():
        """Return API, database, and cache health status."""
        db_ok = await db_manager.ping()
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.app_env,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "database": {
                "connected": db_ok,
                "name": settings.mongodb_db_name,
            },
            "providers": {
                "primary": "coingecko",
                "coingecko_api_key_configured": bool(settings.coingecko_api_key),
                "fallback": "coinpaprika",
            },
            "cache": cache_service.stats(),
        }

    app.include_router(auth_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(market_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(coins_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(watchlist_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(portfolio_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(alerts_routes.router, prefix=settings.api_v1_prefix)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app


app = create_app()
