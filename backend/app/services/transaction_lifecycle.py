from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import write_audit_log
from app.ml.risk_engine import classify_risk
from app.models.models import Device, Notification, NotificationPreference, SecurityAlert, Transaction
from app.services.automation_dispatcher import dispatch_fraud_workflow_event


def get_or_create_preferences(db: Session, user_id: int) -> NotificationPreference:
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user_id).first()
    if not pref:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def emit_notification(
    db: Session,
    *,
    user_id: int,
    category: str,
    severity: str,
    title: str,
    message: str,
    transaction_id: Optional[int] = None,
    tx_ref: Optional[str] = None,
    event_type: str = "system",
    risk_score: Optional[float] = None,
    risk_category: Optional[str] = None,
    transaction_amount: Optional[float] = None,
    currency: str = "BDT",
    transaction_status: Optional[str] = None,
    dedupe_key: Optional[str] = None,
    force_transaction_lifecycle: bool = False,
) -> Optional[Notification]:
    """
    Persist a user-scoped notification with deduplication and preference checks.
    Transaction lifecycle notifications remain enabled for real-time account safety unless explicitly suppressed.
    """
    if dedupe_key:
        existing = db.query(Notification).filter(Notification.dedupe_key == dedupe_key).first()
        if existing:
            return existing

    pref = get_or_create_preferences(db, user_id)
    if not force_transaction_lifecycle:
        category_map = {
            "fraud_alert": pref.fraud_alerts,
            "critical_risk": pref.critical_risk,
            "new_device": pref.new_device_login,
            "connection": pref.account_connections,
            "suspicious_login": pref.suspicious_login,
            "tx_review": pref.tx_review,
        }
        if not category_map.get(category, True):
            return None

    row = Notification(
        user_id=user_id,
        transaction_id=transaction_id,
        tx_ref=tx_ref,
        event_type=event_type,
        category=category,
        severity=severity,
        title=title[:160],
        message=message,
        risk_score=risk_score,
        risk_category=risk_category,
        transaction_amount=transaction_amount,
        currency=currency,
        transaction_status=transaction_status,
        dedupe_key=dedupe_key,
        is_read=False,
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
    except IntegrityError:
        db.rollback()
        if dedupe_key:
            return db.query(Notification).filter(Notification.dedupe_key == dedupe_key).first()
        raise


def enforce_expired_critical_transactions(db: Session, *, user_id: Optional[int] = None) -> int:
    """
    Enforce server-side 5-second automatic rejection deadline on any expired
    'Pending Auto-Rejection' Critical Risk transactions using atomic state transitions.
    """
    now = datetime.now(timezone.utc)
    q = db.query(Transaction).filter(
        Transaction.status == "Pending Auto-Rejection",
        Transaction.auto_reject_deadline.isnot(None),
    )
    if user_id is not None:
        q = q.filter(Transaction.user_id == user_id)

    candidates = q.all()
    rejected_count = 0

    for tx in candidates:
        deadline = tx.auto_reject_deadline
        if deadline is None:
            continue
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        if deadline > now:
            continue

        # Atomic state transition prevents double-processing or race conditions with user cancel
        updated = (
            db.query(Transaction)
            .filter(Transaction.id == tx.id, Transaction.status == "Pending Auto-Rejection")
            .update(
                {"status": "Auto-Rejected", "auto_rejected_at": now},
                synchronize_session="fetch",
            )
        )
        db.commit()
        if updated != 1:
            continue

        rejected_count += 1
        db.refresh(tx)

        if tx.assessment and not tx.assessment.human_decision:
            tx.assessment.human_decision = "Auto-Rejected (5s Deadline Expired)"

        if tx.device_id:
            dev = db.query(Device).filter(Device.id == tx.device_id).first()
            if dev and dev.trust_status != "trusted":
                dev.trust_status = "blocked"
                dev.unusual_tx_count += 1

        # Update existing open alert if present, or ensure critical rejection notice is recorded
        existing_alert = (
            db.query(SecurityAlert)
            .filter(SecurityAlert.transaction_id == tx.id, SecurityAlert.user_id == tx.user_id)
            .first()
        )
        if existing_alert:
            existing_alert.title = f"CRITICAL FRAUD ALERT — Auto-Rejected ({tx.tx_ref})"
        else:
            db.add(
                SecurityAlert(
                    user_id=tx.user_id,
                    transaction_id=tx.id,
                    device_id=tx.device_id,
                    severity="critical",
                    title=f"CRITICAL FRAUD ALERT — Auto-Rejected ({tx.tx_ref})",
                    description=(
                        f"Pending FraudShield authorization ({tx.currency} {tx.amount:,.2f}, "
                        f"score {tx.risk_score:.0f}%) automatically rejected after 5s deadline."
                    ),
                    status="open",
                    is_demo_data=tx.is_demo_data,
                )
            )
        db.commit()

        write_audit_log(
            db,
            user_id=tx.user_id,
            actor_email="system@fraudshield.ai",
            action="CRITICAL_TX_AUTO_REJECTED",
            resource_type="transaction",
            resource_id=tx.tx_ref,
            details={"risk_score": tx.risk_score, "deadline": deadline.isoformat()},
        )

        emit_notification(
            db,
            user_id=tx.user_id,
            category="critical_risk",
            severity="critical",
            title=f"Transaction Rejected ({tx.tx_ref})",
            message=(
                f"Critical-risk transaction {tx.tx_ref} ({tx.currency} {tx.amount:,.2f}, "
                f"Risk {tx.risk_score:.0f}%) was automatically rejected after 5 seconds."
            ),
            transaction_id=tx.id,
            tx_ref=tx.tx_ref,
            event_type="tx_rejected",
            risk_score=tx.risk_score,
            risk_category=classify_risk(tx.risk_score),
            transaction_amount=tx.amount,
            currency=tx.currency,
            transaction_status="Auto-Rejected",
            dedupe_key=f"tx:{tx.id}:tx_rejected",
            force_transaction_lifecycle=True,
        )

        dispatch_fraud_workflow_event(
            event_type="critical_tx_auto_rejected",
            tx_ref=tx.tx_ref,
            amount=tx.amount,
            currency=tx.currency,
            risk_score=tx.risk_score,
            risk_category=classify_risk(tx.risk_score),
            transaction_status="Auto-Rejected",
            source_institution=tx.source_institution,
            recipient_masked=tx.recipient_account_masked,
        )

    return rejected_count
