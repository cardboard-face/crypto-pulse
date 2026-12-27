"""MongoDB asynchronous database connection and index management using PyMongo AsyncMongoClient."""

import logging
from typing import Optional

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.config import get_settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages the PyMongo AsyncMongoClient lifecycle."""

    def __init__(self) -> None:
        self.client: Optional[AsyncMongoClient] = None
        self.db: Optional[AsyncDatabase] = None
        self.connected: bool = False

    async def connect(self) -> None:
        """Initialize MongoDB connection and ensure indexes."""
        settings = get_settings()
        try:
            self.client = AsyncMongoClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=3000,
                connectTimeoutMS=3000,
            )
            self.db = self.client[settings.mongodb_db_name]
            await self.client.admin.command("ping")
            self.connected = True
            logger.info("Connected to MongoDB database '%s'", settings.mongodb_db_name)
            await self._ensure_indexes()
        except PyMongoError as exc:
            self.connected = False
            logger.warning(
                "MongoDB unavailable at '%s': %s. Auth/watchlist/portfolio/alert endpoints will be unavailable until MongoDB is running.",
                settings.mongodb_uri,
                exc,
            )

    async def close(self) -> None:
        """Close the MongoDB client connection."""
        if self.client is not None:
            await self.client.close()
            self.client = None
            self.db = None
            self.connected = False
            logger.info("MongoDB connection closed")

    async def ping(self) -> bool:
        """Check whether MongoDB is reachable."""
        if self.client is None:
            return False
        try:
            await self.client.admin.command("ping")
            self.connected = True
            return True
        except PyMongoError:
            self.connected = False
            return False

    async def _ensure_indexes(self) -> None:
        """Create required indexes for all collections."""
        if self.db is None:
            return

        await self.db["users"].create_index([("email", ASCENDING)], unique=True)
        await self.db["users"].create_index([("username", ASCENDING)], unique=True)

        await self.db["watchlists"].create_index([("user_id", ASCENDING)], unique=True)

        await self.db["portfolios"].create_index([("user_id", ASCENDING)])

        await self.db["transactions"].create_index(
            [("user_id", ASCENDING), ("portfolio_id", ASCENDING), ("transaction_date", DESCENDING)]
        )
        await self.db["transactions"].create_index([("user_id", ASCENDING), ("coin_id", ASCENDING)])

        await self.db["price_alerts"].create_index([("user_id", ASCENDING), ("status", ASCENDING)])
        await self.db["price_alerts"].create_index([("status", ASCENDING), ("coin_id", ASCENDING)])

        logger.info("MongoDB indexes ensured")


db_manager = DatabaseManager()


def get_database() -> AsyncDatabase:
    """FastAPI dependency returning the active AsyncDatabase instance."""
    if db_manager.db is None or not db_manager.connected:
        raise RuntimeError("Database connection is not available")
    return db_manager.db
