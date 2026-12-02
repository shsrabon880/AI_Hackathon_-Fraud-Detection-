import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf_if_cookie_auth
from app.db.database import get_db
from app.models.models import Notification, User
from app.schemas.schemas import NotificationPreferenceUpdate
from app.services.transaction_lifecycle import (
    emit_notification,
    enforce_expired_critical_transactions,
    get_or_create_preferences,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _serialize_notification(n: Notification) -> dict:
    created = n.created_at.isoformat() if hasattr(n.created_at, "isoformat") else str(n.created_at)
    return {
        "id": n.id,
        "user_id": n.user_id,
        "transaction_id": n.transaction_id,
        "tx_ref": n.tx_ref,
        "event_type": n.event_type,
        "category": n.category,
        "severity": n.severity,
        "title": n.title,
        "message": n.message,
        "risk_score": n.risk_score,
        "risk_category": n.risk_category,
        "transaction_amount": n.transaction_amount,
        "currency": n.currency or "BDT",
        "transaction_status": n.transaction_status,
        "is_read": n.is_read,
        "created_at": created,
    }


@router.get("")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_expired_critical_transactions(db, user_id=user.id)
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(50)
        .all()
    )
    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
        .count()
    )
    return {
        "unread_count": unread_count,
        "items": [_serialize_notification(n) for n in rows],
    }


@router.patch("/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.user_id == user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    row.is_read = True
    db.commit()
    return {"id": row.id, "is_read": True}


@router.post("/read-all")
def mark_all_read(
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read."}


@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = get_or_create_preferences(db, user.id)
    return {
        "fraud_alerts": pref.fraud_alerts,
        "critical_risk": pref.critical_risk,
        "new_device_login": pref.new_device_login,
        "account_connections": pref.account_connections,
        "suspicious_login": pref.suspicious_login,
        "tx_review": pref.tx_review,
        "email_notifications": pref.email_notifications,
    }


@router.put("/preferences")
def update_preferences(
    payload: NotificationPreferenceUpdate,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    pref = get_or_create_preferences(db, user.id)
    for field in (
        "fraud_alerts",
        "critical_risk",
        "new_device_login",
        "account_connections",
        "suspicious_login",
        "tx_review",
        "email_notifications",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(pref, field, val)
    db.commit()
    return {
        "fraud_alerts": pref.fraud_alerts,
        "critical_risk": pref.critical_risk,
        "new_device_login": pref.new_device_login,
        "account_connections": pref.account_connections,
        "suspicious_login": pref.suspicious_login,
        "tx_review": pref.tx_review,
        "email_notifications": pref.email_notifications,
    }


@router.get("/stream")
async def notification_stream(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Server-Sent Events (SSE) stream pushing real-time unread notifications for the signed-in user."""

    async def event_generator():
        last_seen_id = -1
        for _ in range(30):
            if await request.is_disconnected():
                break
            enforce_expired_critical_transactions(db, user_id=user.id)
            db.expire_all()
            latest = (
                db.query(Notification)
                .filter(Notification.user_id == user.id)
                .order_by(Notification.id.desc())
                .limit(10)
                .all()
            )
            unread = (
                db.query(Notification)
                .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
                .count()
            )
            top_id = latest[0].id if latest else 0
            if top_id != last_seen_id or last_seen_id == -1:
                last_seen_id = top_id
                payload = {
                    "unread_count": unread,
                    "latest": [_serialize_notification(n) for n in latest],
                }
                yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
