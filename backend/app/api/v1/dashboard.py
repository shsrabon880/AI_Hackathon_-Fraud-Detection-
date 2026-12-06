from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.database import get_db
from app.ml.risk_engine import CRITICAL_RISK_THRESHOLD, classify_risk
from app.models.models import IPIntelligence, Transaction, User
from app.services.transaction_lifecycle import enforce_expired_critical_transactions

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
settings = get_settings()


_FALLBACK_TZ_OFFSETS = {
    "Asia/Dhaka": 6,
    "Europe/Moscow": 3,
    "Asia/Singapore": 8,
    "Asia/Shanghai": 8,
    "Asia/Tokyo": 9,
    "Asia/Dubai": 4,
    "Asia/Riyadh": 3,
    "Asia/Kolkata": 5.5,
    "Europe/London": 0,
    "Europe/Berlin": 1,
    "Europe/Paris": 1,
    "America/New_York": -5,
    "America/Toronto": -5,
    "Australia/Sydney": 11,
}


def _format_live_tz_time(tz_name: str, now_utc: datetime) -> str:
    """Compute the current real-time clock string in the given IANA timezone."""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        offset_hours = _FALLBACK_TZ_OFFSETS.get(tz_name, 0)
        tz = timezone(timedelta(hours=offset_hours))
    local_dt = now_utc.astimezone(tz)
    offset = local_dt.utcoffset() or timedelta(0)
    total_mins = int(offset.total_seconds() // 60)
    sign = "+" if total_mins >= 0 else "-"
    hh, mm = divmod(abs(total_mins), 60)
    offset_label = f"UTC{sign}{hh:02d}" + (f":{mm:02d}" if mm else "")
    return f"{local_dt.strftime('%b %d, %Y %I:%M:%S %p')} ({offset_label})"


def _serialize_ip_intel(row: IPIntelligence) -> dict:
    unified_level = classify_risk(row.risk_score)
    now_utc = datetime.now(timezone.utc)
    live_local_time = _format_live_tz_time(row.timezone, now_utc)
    return {
        "ip_address": row.ip_address,
        "risk_score": row.risk_score,
        "risk_level": unified_level,
        "is_demo_data": row.is_demo_data,
        "risk_summary": [
            {"key": "vpn_proxy", "label": "VPN / Proxy", "value": "Detected" if row.vpn_proxy else "Clean", "status": "danger" if row.vpn_proxy else "safe"},
            {"key": "tor_node", "label": "TOR Node", "value": "Detected" if row.tor_node else "Clean", "status": "danger" if row.tor_node else "safe"},
            {"key": "hosting_dc", "label": "Hosting Data Center", "value": "Yes" if row.hosting_dc else "No", "status": "danger" if row.hosting_dc else "safe"},
            {"key": "known_attacker", "label": "Known Attacker", "value": "Yes" if row.known_attacker else "No", "status": "danger" if row.known_attacker else "safe"},
            {"key": "spam_source", "label": "Spam Source", "value": "Yes" if row.spam_source else "No", "status": "danger" if row.spam_source else "safe"},
            {"key": "abuse_confidence", "label": "Abuse Confidence Score", "value": row.abuse_confidence, "status": "danger" if row.abuse_confidence == "High" else ("warning" if row.abuse_confidence == "Medium" else "safe")},
        ],
        "geo_location": {
            "country": row.country,
            "country_code": row.country_code,
            "region": row.region,
            "city": row.city,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "privacy_notice": "Approximate IP-based geolocation only. IP intelligence does not reveal an exact physical street address.",
        },
        "risk_indicators": [
            {"label": "Anonymous IP", "severity": row.anonymous_ip_severity, "explanation": "Evaluates whether traffic routes through anonymizing proxies, VPN gateways, or relay nodes."},
            {"label": "Recent Abuse Reports", "severity": row.recent_abuse_severity, "explanation": "Aggregates recent threat intelligence abuse reports linked to this IP block."},
            {"label": "Bot Activity", "severity": row.bot_activity_severity, "explanation": "Measures automated headless client or credential-stuffing request signatures."},
            {"label": "Unusual Traffic", "severity": row.unusual_traffic_severity, "explanation": "Detects abnormal request cadence or atypical cross-border banking access."},
            {"label": "Velocity Checks", "severity": row.velocity_checks_severity, "explanation": "Checks short-window transaction burst rate from this IP."},
            {"label": "Blacklist Status", "severity": row.blacklist_status, "explanation": "Checks whether the IP appears on curated threat-intelligence blocklists."},
        ],
        "detailed_information": {
            "ip_address": row.ip_address,
            "asn": row.asn,
            "isp_org": row.isp_org,
            "connection_type": row.connection_type,
            "usage_type": row.usage_type,
            "domain": row.domain,
            "timezone": row.timezone,
            "local_time": live_local_time,
            "server_time_utc": now_utc.isoformat(),
            "ip_age": row.ip_age,
            "last_seen": f"Live ({now_utc.strftime('%H:%M:%S UTC')})",
        },
        "recommendation": {
            "summary": row.recommendation_summary,
            "action": row.recommended_action,
            "severity": "high" if row.risk_score >= CRITICAL_RISK_THRESHOLD else "low",
        },
    }


@router.get("/overview")
def get_dashboard_overview(
    ip_address: Optional[str] = Query(default="103.21.244.0"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_expired_critical_transactions(db, user_id=user.id)
    ip_row = db.query(IPIntelligence).filter(IPIntelligence.ip_address == ip_address).first()
    if not ip_row:
        ip_row = db.query(IPIntelligence).first()
    if not ip_row:
        raise HTTPException(status_code=404, detail="No IP intelligence data available.")

    user_txs = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    high_risk_count = sum(1 for t in user_txs if t.risk_score >= CRITICAL_RISK_THRESHOLD)

    available_ips = [
        {"ip_address": item.ip_address, "city": item.city, "country": item.country, "risk_score": item.risk_score, "risk_level": classify_risk(item.risk_score), "is_demo_data": item.is_demo_data}
        for item in db.query(IPIntelligence).order_by(IPIntelligence.risk_score.desc()).all()
    ]

    return {
        "intel": _serialize_ip_intel(ip_row),
        "available_ips": available_ips,
        "google_maps_configured": bool(settings.GOOGLE_MAPS_API_KEY.strip()),
        "google_maps_api_key": settings.GOOGLE_MAPS_API_KEY.strip() or None,
        "user_summary": {
            "monitored_transactions": len(user_txs),
            "high_risk_transactions": high_risk_count,
        },
    }


@router.get("/ip-intelligence")
def list_ip_intelligence(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(IPIntelligence).order_by(IPIntelligence.risk_score.desc()).all()
    return {"items": [_serialize_ip_intel(r) for r in rows]}
