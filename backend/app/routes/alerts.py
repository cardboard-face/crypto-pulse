"""Protected price alert CRUD endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.dependencies.auth import get_current_user, get_db
from app.schemas.alerts import AlertCreateRequest, AlertOut, AlertUpdateRequest

router = APIRouter(prefix="/alerts", tags=["Price Alerts"])


def _serialize_alert(doc: Dict[str, Any]) -> AlertOut:
    return AlertOut(
        id=str(doc["_id"]),
        coin_id=doc["coin_id"],
        condition=doc["condition"],
        target_value=float(doc.get("target_value", doc.get("target_price", 0))),
        status=doc["status"],
        note=doc.get("note"),
        triggered_price=doc.get("triggered_price"),
        triggered_at=doc.get("triggered_at"),
        created_at=doc["created_at"],
    )


@router.get("", response_model=List[AlertOut])
async def list_alerts(
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Return all active, paused, and triggered alerts for the current user."""
    docs = (
        await db["price_alerts"]
        .find({"user_id": current_user["id"]})
        .sort("created_at", DESCENDING)
        .to_list(length=200)
    )
    return [_serialize_alert(d) for d in docs]


@router.post("", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
async def create_alert(
    payload: AlertCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Create a new price or percentage-change alert."""
    now = datetime.now(timezone.utc)
    doc = {
        "user_id": current_user["id"],
        "coin_id": payload.coin_id,
        "condition": payload.condition,
        "target_value": float(payload.target_value),
        "target_price": float(payload.target_value),
        "status": "active",
        "note": payload.note,
        "triggered_price": None,
        "triggered_at": None,
        "created_at": now,
    }
    res = await db["price_alerts"].insert_one(doc)
    doc["_id"] = res.inserted_id
    return _serialize_alert(doc)


@router.put("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: str,
    payload: AlertUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Update an alert's target, condition, or status."""
    try:
        oid = ObjectId(alert_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid alert ID")

    existing = await db["price_alerts"].find_one({"_id": oid, "user_id": current_user["id"]})
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")

    updates: Dict[str, Any] = {}
    if payload.condition is not None:
        updates["condition"] = payload.condition
    if payload.target_value is not None:
        updates["target_value"] = float(payload.target_value)
        updates["target_price"] = float(payload.target_value)
    if payload.status is not None:
        updates["status"] = payload.status
        if payload.status == "active":
            updates["triggered_at"] = None
            updates["triggered_price"] = None
    if payload.note is not None:
        updates["note"] = payload.note

    if updates:
        await db["price_alerts"].update_one({"_id": oid}, {"$set": updates})
        existing.update(updates)

    return _serialize_alert(existing)


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alert(
    alert_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
):
    """Delete a price alert."""
    try:
        oid = ObjectId(alert_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid alert ID")

    res = await db["price_alerts"].delete_one({"_id": oid, "user_id": current_user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return None
