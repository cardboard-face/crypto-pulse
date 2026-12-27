"""Background price alert evaluator and optional SMTP notifier."""

import asyncio
import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.database import db_manager
from app.services.market_service import market_service

logger = logging.getLogger(__name__)


def _condition_met(
    condition: str,
    target_value: float,
    current_price: Optional[float],
    change_24h: Optional[float],
) -> bool:
    """Evaluate whether an alert condition is satisfied."""
    if condition == "above" and current_price is not None:
        return current_price >= target_value
    if condition == "below" and current_price is not None:
        return current_price <= target_value
    if condition == "pct_change_above" and change_24h is not None:
        return change_24h >= target_value
    if condition == "pct_change_below" and change_24h is not None:
        return change_24h <= target_value
    return False


def _send_email_notification(to_email: str, coin_id: str, condition: str, target: float, price: float) -> None:
    """Send optional SMTP email when an alert triggers."""
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from_email or not to_email:
        return
    try:
        msg = EmailMessage()
        msg["Subject"] = f"CryptoPulse Alert Triggered: {coin_id.upper()}"
        msg["From"] = settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(
            f"Your alert for {coin_id} ({condition} {target}) was triggered at ${price:,.4f} USD."
        )
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except Exception as exc:
        logger.warning("Failed to send alert email to %s: %s", to_email, exc)


async def evaluate_active_alerts(db: Any) -> int:
    """Check all active alerts in a single batched price request and mark triggered ones."""
    active_alerts: List[Dict[str, Any]] = await db["price_alerts"].find(
        {"status": "active"}
    ).to_list(length=500)

    if not active_alerts:
        return 0

    coin_ids = sorted({a["coin_id"] for a in active_alerts})
    price_res = await market_service.get_simple_prices(ids=",".join(coin_ids), vs_currencies="usd")
    prices_map = price_res.get("data") or {}

    triggered_count = 0
    now = datetime.now(timezone.utc)

    for alert in active_alerts:
        coin_data = prices_map.get(alert["coin_id"]) or {}
        current_price = coin_data.get("usd")
        change_24h = coin_data.get("usd_24h_change")
        target = float(alert.get("target_value", alert.get("target_price", 0)))

        if _condition_met(alert["condition"], target, current_price, change_24h):
            await db["price_alerts"].update_one(
                {"_id": alert["_id"]},
                {
                    "$set": {
                        "status": "triggered",
                        "triggered_price": current_price,
                        "triggered_at": now,
                    }
                },
            )
            triggered_count += 1
            logger.info(
                "Triggered alert %s for %s (%s %s) at price=%s",
                alert["_id"],
                alert["coin_id"],
                alert["condition"],
                target,
                current_price,
            )

            settings = get_settings()
            if settings.smtp_host and current_price is not None:
                user = await db["users"].find_one({"_id": alert["user_id"]})
                if user and user.get("email"):
                    _send_email_notification(
                        user["email"], alert["coin_id"], alert["condition"], target, current_price
                    )

    return triggered_count


class AlertMonitor:
    """Periodic background task that evaluates active price alerts."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run_loop())
            logger.info("Price alert background monitor started")

    async def stop(self) -> None:
        if self._task is not None and not self._task.done():
            self._stop_event.set()
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            logger.info("Price alert background monitor stopped")

    async def _run_loop(self) -> None:
        settings = get_settings()
        interval = max(15, settings.alert_poll_interval_seconds)
        while not self._stop_event.is_set():
            try:
                if db_manager.connected and db_manager.db is not None:
                    await evaluate_active_alerts(db_manager.db)
            except Exception as exc:
                logger.warning("Alert monitor cycle error: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue


alert_monitor = AlertMonitor()
