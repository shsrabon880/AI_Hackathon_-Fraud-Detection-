import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import check_rate_limit, get_current_user, verify_csrf_if_cookie_auth, write_audit_log
from app.core.config import get_settings
from app.core.security import mask_account
from app.db.database import get_db
from app.ml.risk_engine import classify_risk
from app.models.models import (
    Connector,
    Device,
    RecipientSearchHistory,
    RiskAssessment,
    SecurityAlert,
    Transaction,
    User,
)

router = APIRouter(prefix="/recipient-intel", tags=["Recipient Intelligence Center"])
settings = get_settings()

# Operator prefix map for Bangladeshi mobile numbers
BD_OPERATOR_MAP = {
    "017": "Grameenphone",
    "013": "Grameenphone",
    "018": "Robi",
    "019": "Banglalink",
    "014": "Banglalink",
    "016": "Airtel (Robi)",
    "015": "Teletalk",
}


def _normalize_bd_phone(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-\(\)]", "", (raw or "").strip())
    if cleaned.startswith("+880"):
        local = "0" + cleaned[4:]
    elif cleaned.startswith("880"):
        local = "0" + cleaned[3:]
    else:
        local = cleaned

    is_valid = bool(re.match(r"^01[3-9]\d{8}$", local))
    prefix = local[:3] if len(local) >= 3 else ""
    operator = BD_OPERATOR_MAP.get(prefix, "Unknown Operator")
    return {
        "raw": raw.strip(),
        "normalized_local": local,
        "international": f"+88{local}" if is_valid else raw.strip(),
        "is_valid": is_valid,
        "operator": operator if is_valid else "Not Available (Invalid BD Prefix)",
    }


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


# Clearly labelled DEMO DATA & Consented Judge Demonstration Profiles
CONSENTED_DEMO_PHONES: Dict[str, Dict[str, Any]] = {
    "01782670589": {
        "verified_name": "Srabon",
        "age": 24,
        "address": "Mirpur DOHS, Dhaka 1216",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.8365,
        "longitude": 90.3695,
        "provider": "bKash / BRAC Bank",
        "account_verification": "Verified",
        "number_verification": "Verified (Consented Demo Profile)",
        "scenario": "Scenario A — Verified Team Demo Profile (Low Risk)",
        "risk_score": 12.0,
        "confidence": 94,
        "scam_indicators": [],
        "complaints": 0,
        "public_risk_info": "Clean verified account with consistent Dhaka activity.",
        "demo_transactions": [
            {"tx_ref": "DEMO-SR-101", "days_ago": 1, "amount": 4500.0, "method": "MFS Transfer", "provider": "bKash", "sender_masked": "****1200", "recipient_masked": "****0589", "recipient_name": "Srabon", "status": "Completed", "location": "Dhaka, Bangladesh", "lat": 23.8365, "lon": 90.3695, "risk_score": 11.0},
            {"tx_ref": "DEMO-SR-102", "days_ago": 5, "amount": 12000.0, "method": "NPSB Transfer", "provider": "BRAC Bank", "sender_masked": "****1200", "recipient_masked": "****0589", "recipient_name": "Srabon", "status": "Completed", "location": "Dhaka, Bangladesh", "lat": 23.8103, "lon": 90.4125, "risk_score": 12.0},
            {"tx_ref": "DEMO-SR-103", "days_ago": 11, "amount": 2200.0, "method": "Payment", "provider": "bKash", "sender_masked": "****0589", "recipient_masked": "****8831", "recipient_name": "Shwapno Superstore", "status": "Completed", "location": "Mirpur, Dhaka", "lat": 23.8223, "lon": 90.3654, "risk_score": 9.0},
        ],
    },
    "01858500761": {
        "verified_name": "Hasibur Rahman",
        "age": 25,
        "address": "Dhanmondi Road 9/A, Dhaka 1209",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.7461,
        "longitude": 90.3742,
        "provider": "Nagad / City Bank",
        "account_verification": "Verified",
        "number_verification": "Verified (Consented Demo Profile)",
        "scenario": "Scenario A — Verified Team Demo Profile (Low Risk)",
        "risk_score": 16.0,
        "confidence": 92,
        "scam_indicators": [],
        "complaints": 0,
        "public_risk_info": "No scam reports. Normal peer-to-peer and merchant transfers.",
        "demo_transactions": [
            {"tx_ref": "DEMO-HR-201", "days_ago": 2, "amount": 6800.0, "method": "MFS Send Money", "provider": "Nagad", "sender_masked": "****1200", "recipient_masked": "****0761", "recipient_name": "Hasibur Rahman", "status": "Completed", "location": "Dhanmondi, Dhaka", "lat": 23.7461, "lon": 90.3742, "risk_score": 14.0},
            {"tx_ref": "DEMO-HR-202", "days_ago": 9, "amount": 15500.0, "method": "BEFTN Transfer", "provider": "City Bank", "sender_masked": "****0761", "recipient_masked": "****5502", "recipient_name": "Nadia Rahman", "status": "Completed", "location": "Dhaka, Bangladesh", "lat": 23.7808, "lon": 90.4071, "risk_score": 16.0},
        ],
    },
    "01788930055": {
        "verified_name": "Nazia Islam",
        "age": 23,
        "address": "Banani Block F, Dhaka 1213",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.7937,
        "longitude": 90.4066,
        "provider": "bKash / Eastern Bank Limited (EBL)",
        "account_verification": "Verified",
        "number_verification": "Verified (Consented Demo Profile)",
        "scenario": "Scenario A — Verified Team Demo Profile (Low Risk)",
        "risk_score": 15.0,
        "confidence": 93,
        "scam_indicators": [],
        "complaints": 0,
        "public_risk_info": "Verified student & personal wallet with zero fraud hits.",
        "demo_transactions": [
            {"tx_ref": "DEMO-NI-301", "days_ago": 3, "amount": 3400.0, "method": "MFS Send Money", "provider": "bKash", "sender_masked": "****1200", "recipient_masked": "****0055", "recipient_name": "Nazia Islam", "status": "Completed", "location": "Banani, Dhaka", "lat": 23.7937, "lon": 90.4066, "risk_score": 13.0},
            {"tx_ref": "DEMO-NI-302", "days_ago": 14, "amount": 9200.0, "method": "Card Payment", "provider": "Eastern Bank Limited (EBL)", "sender_masked": "****0055", "recipient_masked": "****3319", "recipient_name": "Chaldal Groceries", "status": "Completed", "location": "Dhaka, Bangladesh", "lat": 23.7937, "lon": 90.4066, "risk_score": 15.0},
        ],
    },
    "01776277356": {
        "verified_name": "Mehedi Hassan Minhaz",
        "age": 25,
        "address": "Uttara Sector 7, Dhaka 1230",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.8759,
        "longitude": 90.3795,
        "provider": "Rocket (DBBL MFS) / Dutch-Bangla Bank",
        "account_verification": "Verified",
        "number_verification": "Verified (Consented Demo Profile)",
        "scenario": "Scenario B — Elevated Velocity Demo Profile (Medium Risk)",
        "risk_score": 46.0,
        "confidence": 85,
        "scam_indicators": ["Recent high-value late-night transfer velocity (DEMO)"],
        "complaints": 1,
        "public_risk_info": "1 unverified velocity flag in demonstration scenario; confirm before large transfers.",
        "demo_transactions": [
            {"tx_ref": "DEMO-MM-401", "days_ago": 1, "amount": 38000.0, "method": "Rocket Transfer", "provider": "Rocket (DBBL MFS)", "sender_masked": "****1200", "recipient_masked": "****7356", "recipient_name": "Mehedi Hassan Minhaz", "status": "Pending Review", "location": "Uttara, Dhaka", "lat": 23.8759, "lon": 90.3795, "risk_score": 46.0},
            {"tx_ref": "DEMO-MM-402", "days_ago": 6, "amount": 11500.0, "method": "Bank Transfer", "provider": "Dutch-Bangla Bank Limited", "sender_masked": "****7356", "recipient_masked": "****2210", "recipient_name": "TechGadgets BD", "status": "Completed", "location": "Dhaka, Bangladesh", "lat": 23.8759, "lon": 90.3795, "risk_score": 24.0},
        ],
    },
    "01315244948": {
        "verified_name": "Nihar Ranjan Roy",
        "age": 24,
        "address": "Motijheel Commercial Area, Dhaka 1000",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.7330,
        "longitude": 90.4172,
        "provider": "bKash / Islami Bank Bangladesh",
        "account_verification": "Verified",
        "number_verification": "Verified (Consented Demo Profile)",
        "scenario": "Scenario A — Verified Team Demo Profile (Low Risk)",
        "risk_score": 18.0,
        "confidence": 91,
        "scam_indicators": [],
        "complaints": 0,
        "public_risk_info": "Consistent verified business/personal profile with clean history.",
        "demo_transactions": [
            {"tx_ref": "DEMO-NR-501", "days_ago": 2, "amount": 7500.0, "method": "MFS Transfer", "provider": "bKash", "sender_masked": "****1200", "recipient_masked": "****4948", "recipient_name": "Nihar Ranjan Roy", "status": "Completed", "location": "Motijheel, Dhaka", "lat": 23.7330, "lon": 90.4172, "risk_score": 18.0},
            {"tx_ref": "DEMO-NR-502", "days_ago": 8, "amount": 14000.0, "method": "IBBL Transfer", "provider": "Islami Bank Bangladesh", "sender_masked": "****4948", "recipient_masked": "****9900", "recipient_name": "Rahim Enterprise", "status": "Completed", "location": "Dhaka, Bangladesh", "lat": 23.7330, "lon": 90.4172, "risk_score": 14.0},
        ],
    },
    # Judge Scenario A / B / C profiles
    "01711889900": {
        "verified_name": "Rahim Enterprise (Md. Abdur Rahim)",
        "age": 42,
        "address": "45 Motijheel C/A, Dhaka 1000",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.7330,
        "longitude": 90.4172,
        "provider": "bKash / BRAC Bank Merchant",
        "account_verification": "Verified",
        "number_verification": "Verified (Judge Scenario A)",
        "scenario": "Scenario A — Low Risk Verified Merchant",
        "risk_score": 14.0,
        "confidence": 95,
        "scam_indicators": [],
        "complaints": 0,
        "public_risk_info": "Long-standing verified commercial merchant account.",
        "demo_transactions": [
            {"tx_ref": "DEMO-SCENA-01", "days_ago": 4, "amount": 12500.0, "method": "Merchant Payment", "provider": "bKash", "sender_masked": "****1200", "recipient_masked": "****9900", "recipient_name": "Rahim Enterprise", "status": "Completed", "location": "Motijheel, Dhaka", "lat": 23.7330, "lon": 90.4172, "risk_score": 14.0},
        ],
    },
    "01855992211": {
        "verified_name": "Tariqul Islam (New Merchant Hub)",
        "age": 31,
        "address": "Road 7, Dhanmondi, Dhaka 1205",
        "city": "Dhaka, Bangladesh",
        "latitude": 23.7461,
        "longitude": 90.3742,
        "provider": "Nagad / City Bank",
        "account_verification": "Pending Verification",
        "number_verification": "Partially Verified (Judge Scenario B)",
        "scenario": "Scenario B — Medium Risk (Unusual Patterns & Incomplete Verification)",
        "risk_score": 65.0,
        "confidence": 82,
        "scam_indicators": ["Incomplete KYC verification", "Unusual VPN session origin (Singapore)"],
        "complaints": 1,
        "public_risk_info": "Moderate anomaly detected. Verify identity before high-value payment.",
        "demo_transactions": [
            {"tx_ref": "DEMO-SCENB-01", "days_ago": 1, "amount": 46500.0, "method": "Bank Transfer", "provider": "City Bank", "sender_masked": "****1200", "recipient_masked": "****2211", "recipient_name": "Tariqul Islam", "status": "Pending Review", "location": "Singapore (VPN Approx)", "lat": 1.3521, "lon": 103.8198, "risk_score": 65.0},
        ],
    },
    "01999884433": {
        "verified_name": "Synthetic High-Risk Mule Account",
        "age": None,
        "address": "Unverified / Cross-Border Proxy",
        "city": "Moscow, Russia (TOR Exit)",
        "latitude": 55.7558,
        "longitude": 37.6173,
        "provider": "Unknown External Gateway / MFS",
        "account_verification": "Not Verified",
        "number_verification": "Flagged High Risk (Judge Scenario C)",
        "scenario": "Scenario C — High Risk (Multiple Verified Demo Fraud Indicators)",
        "risk_score": 92.0,
        "confidence": 96,
        "scam_indicators": [
            "Linked to TOR / Hosting Data Center IP (103.21.244.0)",
            "Rapid cash-out mule fan-out pattern",
            "Multiple synthetic fraud complaints",
        ],
        "complaints": 6,
        "public_risk_info": "Critical demonstration risk: matches multiple synthetic mule and takeover indicators.",
        "demo_transactions": [
            {"tx_ref": "DEMO-SCENC-01", "days_ago": 0, "amount": 145000.0, "method": "Cash Out", "provider": "BRAC Bank", "sender_masked": "****1200", "recipient_masked": "****4433", "recipient_name": "Offshore Mule Wallet", "status": "Auto-Rejected", "location": "Moscow, Russia", "lat": 55.7558, "lon": 37.6173, "risk_score": 92.0},
            {"tx_ref": "DEMO-SCENC-02", "days_ago": 3, "amount": 68000.0, "method": "Wire Transfer", "provider": "City Bank", "sender_masked": "****4433", "recipient_masked": "****4491", "recipient_name": "Alexey Volkov", "status": "Flagged", "location": "Moscow, Russia", "lat": 55.7558, "lon": 37.6173, "risk_score": 88.0},
        ],
    },
}

DEMO_BANK_ACCOUNTS: Dict[str, Dict[str, Any]] = {
    "100234567890": {
        "bank_code": "brac_bank",
        "account_holder": "Srabon Rahman (Demo Verified)",
        "account_type": "Savings Account",
        "verification_status": "Verified",
        "risk_score": 12.0,
        "complaints": 0,
        "indicators": ["Consistent payroll & bill payment history", "Authorized sandbox account match"],
    },
    "200112233445": {
        "bank_code": "city_bank",
        "account_holder": "Hasibur Rahman (Demo Verified)",
        "account_type": "Current Account",
        "verification_status": "Verified",
        "risk_score": 18.0,
        "complaints": 0,
        "indicators": ["Verified commercial account", "Clean beneficiary graph"],
    },
    "300998877665": {
        "bank_code": "dhaka_bank",
        "account_holder": "Tariqul Islam (Demo Pending)",
        "account_type": "Merchant Current",
        "verification_status": "Pending Verification",
        "risk_score": 56.0,
        "complaints": 1,
        "indicators": ["Recent high-value cross-channel spike", "Awaiting secondary KYC document"],
    },
    "400999884491": {
        "bank_code": "islami_bank",
        "account_holder": "Unverified Offshore Proxy (Demo Flagged)",
        "account_type": "Unknown / Restricted",
        "verification_status": "Not Verified",
        "risk_score": 89.0,
        "complaints": 5,
        "indicators": ["Linked to flagged TOR IP transfers", "Repeated high-risk beneficiary alerts"],
    },
}


class BankLookupRequest(BaseModel):
    bank_code: str = Field(..., min_length=2, max_length=64)
    bank_name: str = Field(..., min_length=2, max_length=120)
    account_number: str = Field(..., min_length=4, max_length=32)
    account_holder_name: Optional[str] = Field(default=None, max_length=120)
    account_type: Optional[str] = Field(default=None, max_length=64)


class AIReportRequest(BaseModel):
    subject_type: str = Field(..., pattern="^(phone|bank)$")
    masked_identifier: str = Field(..., min_length=2, max_length=64)
    risk_score: float = Field(..., ge=0, le=100)
    risk_level: str = Field(..., max_length=32)
    verification_status: str = Field(..., max_length=80)
    factors: List[Dict[str, Any]] = Field(default_factory=list)
    consent_granted: bool = False


@router.get("/scenarios")
def list_demo_scenarios(user: User = Depends(get_current_user)):
    """Return consented demo phone numbers & judge scenarios (clearly marked DEMO DATA)."""
    return {
        "is_demo_data": True,
        "team_profiles": [
            {
                "phone": k,
                "name": CONSENTED_DEMO_PHONES[k]["verified_name"],
                "age": CONSENTED_DEMO_PHONES[k]["age"],
                "risk_score": CONSENTED_DEMO_PHONES[k]["risk_score"],
                "risk_level": classify_risk(CONSENTED_DEMO_PHONES[k]["risk_score"]),
            }
            for k in ("01782670589", "01858500761", "01788930055", "01776277356", "01315244948")
        ],
        "judge_scenarios": [
            {"id": "A", "label": "Scenario A: Low Risk", "phone": "01782670589", "bank_code": "brac_bank", "bank_account": "100234567890"},
            {"id": "B", "label": "Scenario B: Medium Risk", "phone": "01855992211", "bank_code": "dhaka_bank", "bank_account": "300998877665"},
            {"id": "C", "label": "Scenario C: High Risk", "phone": "01999884433", "bank_code": "islami_bank", "bank_account": "400999884491"},
        ],
    }


@router.get("/phone")
def phone_intelligence_lookup(
    phone: str = Query(..., min_length=6, max_length=24),
    demo_mode: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_rate_limit(f"phone-lookup:{user.id}", max_requests=40, window_seconds=60)
    parsed = _normalize_bd_phone(phone)
    local = parsed["normalized_local"]
    last4 = local[-4:] if len(local) >= 4 else local
    now = _now_utc()

    demo_entry = CONSENTED_DEMO_PHONES.get(local) if demo_mode else None

    # Fetch ONLY authenticated user's own stored transactions matching this number
    user_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.tx_timestamp.desc())
        .all()
    )
    matched_user_txs = [
        t
        for t in user_txs
        if (last4 and last4 in t.recipient_account_masked)
        or (demo_entry and demo_entry["verified_name"].lower() in t.recipient_name.lower())
    ]

    # Build authorized + demo transaction list (never claiming private access to strangers' data)
    tx_rows: List[Dict[str, Any]] = []
    for t in matched_user_txs:
        ts = t.tx_timestamp if t.tx_timestamp.tzinfo else t.tx_timestamp.replace(tzinfo=timezone.utc)
        tx_rows.append({
            "tx_ref": t.tx_ref,
            "date": ts.strftime("%Y-%m-%d"),
            "time": ts.strftime("%H:%M:%S UTC"),
            "amount": t.amount,
            "currency": t.currency,
            "sender_masked": mask_account(user.user_code),
            "recipient_masked": t.recipient_account_masked,
            "recipient_name": t.recipient_name,
            "payment_method": t.tx_type,
            "provider": t.source_institution,
            "status": t.status,
            "location": t.location_label or "Not Available",
            "latitude": t.latitude,
            "longitude": t.longitude,
            "risk_score": t.risk_score,
            "data_origin": "USER_AUTHORIZED_LEDGER",
        })

    if demo_entry:
        existing_refs = {r["tx_ref"] for r in tx_rows}
        for dt in demo_entry["demo_transactions"]:
            if dt["tx_ref"] in existing_refs:
                continue
            ts = now - timedelta(days=dt["days_ago"], hours=2)
            tx_rows.append({
                "tx_ref": dt["tx_ref"],
                "date": ts.strftime("%Y-%m-%d"),
                "time": ts.strftime("%H:%M:%S UTC"),
                "amount": dt["amount"],
                "currency": "BDT",
                "sender_masked": dt["sender_masked"],
                "recipient_masked": dt["recipient_masked"],
                "recipient_name": dt["recipient_name"],
                "payment_method": dt["method"],
                "provider": dt["provider"],
                "status": dt["status"],
                "location": dt["location"],
                "latitude": dt["lat"],
                "longitude": dt["lon"],
                "risk_score": dt["risk_score"],
                "data_origin": "DEMO DATA",
            })

    total_tx = len(tx_rows)
    total_vol = round(sum(r["amount"] for r in tx_rows), 2)
    previous_recipients = sorted({r["recipient_name"] for r in tx_rows})
    suspicious_count = sum(1 for r in tx_rows if r["risk_score"] >= 70 or r["status"] in ("Flagged", "Auto-Rejected", "Pending Review"))

    if demo_entry:
        max_seen = max([r["risk_score"] for r in tx_rows] + [demo_entry["risk_score"]])
        risk_score = round(max_seen, 1)
        confidence = demo_entry["confidence"]
        scam_indicators = demo_entry["scam_indicators"]
        complaints = demo_entry["complaints"]
        profile = {
            "mobile_number": parsed["international"],
            "verified_name": demo_entry["verified_name"],
            "age": f"{demo_entry['age']} years (Consented Demo)" if demo_entry["age"] is not None else "Not Available",
            "address": demo_entry["address"],
            "city": demo_entry["city"],
            "latitude": demo_entry["latitude"],
            "longitude": demo_entry["longitude"],
            "mobile_operator": parsed["operator"],
            "format_valid": parsed["is_valid"],
            "number_verification_status": demo_entry["number_verification"],
            "account_verification_status": demo_entry["account_verification"],
            "public_risk_info": demo_entry["public_risk_info"],
            "last_verified_at": now.isoformat(),
            "is_demo_data": True,
            "scenario_label": demo_entry["scenario"],
        }
    else:
        # Honest report for any unverified / non-demo number
        risk_score = 35.0 if not parsed["is_valid"] else (max((r["risk_score"] for r in tx_rows), default=22.0))
        confidence = 65 if parsed["is_valid"] else 40
        scam_indicators = ["Number format invalid for Bangladesh mobile network"] if not parsed["is_valid"] else []
        complaints = 0
        profile = {
            "mobile_number": parsed["international"],
            "verified_name": "Not Available (Private identity requires owner consent)",
            "age": "Not Available",
            "address": "Not Available",
            "city": "Bangladesh" if parsed["is_valid"] else "Unknown",
            "latitude": 23.8103,
            "longitude": 90.4125,
            "mobile_operator": parsed["operator"],
            "format_valid": parsed["is_valid"],
            "number_verification_status": "Format Valid — Unverified External Number" if parsed["is_valid"] else "Invalid Format",
            "account_verification_status": "Verification Unavailable",
            "public_risk_info": "No verified public scam reports. Private subscriber & transaction records are never accessed without authorization.",
            "last_verified_at": now.isoformat(),
            "is_demo_data": False,
            "scenario_label": "Live Validation & User-Authorized Ledger Check",
        }

    risk_level = classify_risk(risk_score)

    risk_factors = [
        {"factor": "Number Format & Carrier Validation", "score": 5 if parsed["is_valid"] else 45, "severity": "low" if parsed["is_valid"] else "medium", "explanation": f"Detected carrier prefix: {parsed['operator']}."},
        {"factor": "Account & Identity Verification", "score": 10 if profile["account_verification_status"] == "Verified" else (42 if "Pending" in profile["account_verification_status"] else 80), "severity": "low" if profile["account_verification_status"] == "Verified" else "medium", "explanation": f"Status: {profile['account_verification_status']}."},
        {"factor": "Verified Complaint & Scam Signals", "score": min(95, complaints * 18), "severity": "high" if complaints >= 3 else ("medium" if complaints >= 1 else "low"), "explanation": f"{complaints} verified complaint/flag indicator(s) recorded."},
        {"factor": "Authorized Transaction Patterns", "score": min(95, suspicious_count * 30 + (10 if total_tx > 0 else 15)), "severity": "high" if suspicious_count > 0 and risk_score >= 70 else ("medium" if suspicious_count > 0 else "low"), "explanation": f"{total_tx} authorized/demo transaction(s) analyzed; {suspicious_count} flagged."},
    ]

    recommended_action = (
        "Critical Risk (80–100%) — Automatic Rejection Triggered."
        if risk_score >= 80
        else "Normal / Review Risk (0–79%) — Proceed with standard review and confirmation workflow."
    )

    evidence_sources = [
        {
            "source_name": "BD Telecom Prefix Validator",
            "source_type": "Verified Deterministic Check",
            "verification_status": "Verified" if parsed["is_valid"] else "Failed",
            "last_checked": now.isoformat(),
            "confidence": "High (100%)",
            "details": f"Validated {parsed['international']} -> {parsed['operator']}.",
        },
        {
            "source_name": "Authenticated User Transaction Ledger",
            "source_type": "Authorized User Data",
            "verification_status": "Verified",
            "last_checked": now.isoformat(),
            "confidence": "High",
            "details": f"Matched {len(matched_user_txs)} record(s) belonging exclusively to {user.email}.",
        },
        {
            "source_name": "FraudShield Judge Demo & Consented Registry" if demo_entry else "Public Threat & Privacy Gate",
            "source_type": "DEMO DATA (Synthetic)" if demo_entry else "Privacy Control",
            "verification_status": profile["account_verification_status"],
            "last_checked": now.isoformat(),
            "confidence": f"{confidence}%",
            "details": profile["public_risk_info"],
        },
    ]

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="RECIPIENT_PHONE_LOOKUP",
        resource_type="recipient_phone",
        resource_id=mask_account(local),
        details={"risk_score": risk_score, "demo_mode": bool(demo_entry)},
    )

    return {
        "profile": profile,
        "risk_analysis": {
            "risk_score": risk_score,
            "risk_level": risk_level,
            "confidence": confidence,
            "complaints_count": complaints,
            "scam_indicators": scam_indicators,
            "recommended_action": recommended_action,
            "risk_factors": risk_factors,
        },
        "transaction_intelligence": {
            "total_transactions": total_tx,
            "total_volume": total_vol,
            "frequency_label": f"{total_tx} tx in recent window" if total_tx else "No accessible transactions",
            "suspicious_relationships": suspicious_count,
            "previous_recipients": previous_recipients,
            "transactions": tx_rows,
            "privacy_notice": "Displays only transactions owned by your account, authorized providers, or clearly labelled DEMO DATA. Never accesses private stranger records.",
        },
        "evidence_sources": evidence_sources,
    }


@router.post("/bank")
def bank_account_lookup(
    payload: BankLookupRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    check_rate_limit(f"bank-lookup:{user.id}", max_requests=30, window_seconds=60)
    digits = re.sub(r"\D", "", payload.account_number.strip())
    if len(digits) < 4:
        raise HTTPException(status_code=400, detail="Enter a valid bank account number (minimum 4 digits).")

    masked_acct = mask_account(digits)
    last4 = digits[-4:]
    now = _now_utc()

    connector = (
        db.query(Connector)
        .filter(Connector.user_id == user.id, Connector.institution_code == payload.bank_code)
        .first()
    )
    demo_bank = DEMO_BANK_ACCOUNTS.get(digits)

    user_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.tx_timestamp.desc())
        .all()
    )
    matched_txs = [
        t
        for t in user_txs
        if (last4 in t.recipient_account_masked)
        or (payload.bank_name.lower() in (t.source_institution or "").lower() and last4 in t.recipient_account_masked)
    ]

    if demo_bank:
        verification_status = demo_bank["verification_status"]
        holder_name = demo_bank["account_holder"]
        account_type = payload.account_type or demo_bank["account_type"]
        risk_score = demo_bank["risk_score"]
        complaints = demo_bank["complaints"]
        indicators = demo_bank["indicators"]
        is_demo = True
    elif connector and connector.connection_status == "Connected" and connector.masked_account and last4 in connector.masked_account:
        verification_status = "Verified"
        holder_name = payload.account_holder_name or user.full_name
        account_type = payload.account_type or "Connected Sandbox Account"
        risk_score = 15.0
        complaints = 0
        indicators = ["Matched user's own connected sandbox bank connector"]
        is_demo = True
    else:
        verification_status = "Verification Unavailable"
        holder_name = "Not Available (Unauthorized external bank account)"
        account_type = payload.account_type or "Not Available"
        risk_score = max((t.risk_score for t in matched_txs), default=32.0)
        complaints = sum(1 for t in matched_txs if t.risk_score >= 70)
        indicators = [
            "Real bank account holder verification requires an authorized open-banking API.",
            f"{len(matched_txs)} matching record(s) found in your own transaction ledger.",
        ]
        is_demo = False

    risk_level = classify_risk(risk_score)
    risk_factors = [
        {"factor": "Bank Account Verification Status", "score": 10 if verification_status == "Verified" else (48 if "Pending" in verification_status else 75), "severity": "low" if verification_status == "Verified" else "medium", "explanation": f"Account status: {verification_status}."},
        {"factor": "Prior Fraud Complaints & Watchlist", "score": min(95, complaints * 20), "severity": "high" if complaints >= 3 else ("medium" if complaints >= 1 else "low"), "explanation": f"{complaints} complaint/risk hit(s) in authorized/demo records."},
        {"factor": "Connector & Ledger Relationship", "score": 15 if connector and connector.connection_status == "Connected" else 35, "severity": "low" if connector and connector.connection_status == "Connected" else "medium", "explanation": f"Institution connector status: {connector.connection_status if connector else 'Not Connected'}."},
    ]

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="BANK_ACCOUNT_LOOKUP",
        resource_type="bank_account",
        resource_id=f"{payload.bank_code}:{masked_acct}",
        details={"verification_status": verification_status, "risk_score": risk_score},
    )

    return {
        "bank_code": payload.bank_code,
        "bank_name": payload.bank_name,
        "masked_account": masked_acct,
        "account_verification_status": verification_status,
        "account_holder_name": holder_name,
        "account_type": account_type,
        "verified_at": now.isoformat(),
        "is_demo_data": is_demo,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "complaints_count": complaints,
        "risk_indicators": indicators,
        "risk_factors": risk_factors,
        "matched_transactions": [
            {
                "tx_ref": t.tx_ref,
                "date": (t.tx_timestamp if t.tx_timestamp.tzinfo else t.tx_timestamp.replace(tzinfo=timezone.utc)).strftime("%Y-%m-%d"),
                "amount": t.amount,
                "currency": t.currency,
                "source_institution": t.source_institution,
                "status": t.status,
                "risk_score": t.risk_score,
            }
            for t in matched_txs
        ],
        "evidence_sources": [
            {
                "source_name": f"{payload.bank_name} Connector / Open-Banking Gate",
                "source_type": "DEMO DATA" if is_demo else "Privacy-Enforced Verification Gate",
                "verification_status": verification_status,
                "last_checked": now.isoformat(),
                "confidence": "High" if is_demo else "Limited (No Direct Bank API)",
                "details": "Never collects banking passwords, PINs, or OTPs.",
            }
        ],
    }


@router.post("/ai-report")
async def generate_ai_intelligence_report(
    payload: AIReportRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    if not payload.consent_granted:
        raise HTTPException(
            status_code=400,
            detail="Explicit user privacy consent is required before generating an AI intelligence report.",
        )

    check_rate_limit(f"ai-report:{user.id}", max_requests=20, window_seconds=60)
    top_factors = "; ".join(f"{f.get('factor')}: {f.get('explanation')}" for f in payload.factors[:4])

    if settings.OPENAI_API_KEY.strip():
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY.strip()}"},
                    json={
                        "model": settings.OPENAI_MODEL,
                        "temperature": 0.2,
                        "max_tokens": 220,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are FraudShield's financial risk analyst. Summarize masked recipient risk concisely in 3 bullet points with clear security advice. Never claim unverified facts.",
                            },
                            {
                                "role": "user",
                                "content": f"Type: {payload.subject_type}, Masked ID: {payload.masked_identifier}, Score: {payload.risk_score}/100 ({payload.risk_level}), Status: {payload.verification_status}. Factors: {top_factors}",
                            },
                        ],
                    },
                )
            if resp.status_code == 200:
                ai_text = resp.json()["choices"][0]["message"]["content"]
                return {
                    "summary": ai_text,
                    "engine": f"OpenAI ({settings.OPENAI_MODEL})",
                    "source_type": "AI-Generated Analysis (External OpenAI API)",
                    "disclaimer": "AI-generated summary based strictly on consented masked telemetry. Not verified financial evidence.",
                }
        except Exception:
            pass

    # Honest local fallback when OPENAI_API_KEY is not configured
    action_advice = (
        "Do NOT transfer funds until identity is verified out-of-band."
        if payload.risk_score >= 70
        else ("Proceed carefully and confirm recipient identity directly." if payload.risk_score >= 31 else "No major risk anomalies observed in authorized records.")
    )
    fallback_text = (
        f"AI Risk Summary ({payload.risk_level} — {payload.risk_score}/100):\n"
        f"• Verification Status: {payload.verification_status} for masked target {payload.masked_identifier}.\n"
        f"• Key Signals: {top_factors or 'Baseline format and authorization checks evaluated.'}\n"
        f"• Security Recommendation: {action_advice}"
    )

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="AI_RECIPIENT_REPORT_GENERATED",
        resource_type=payload.subject_type,
        resource_id=payload.masked_identifier,
    )

    return {
        "summary": fallback_text,
        "engine": "FraudShield Local Explainable Summarizer",
        "source_type": "AI-Generated Analysis (Local Engine — set OPENAI_API_KEY in .env for OpenAI GPT)",
        "disclaimer": "AI-generated analysis based only on authorized masked data — never treated as verified banking proof.",
    }


class UnifiedLookupRequest(BaseModel):
    identifier_type: str = Field(
        ...,
        pattern="^(phone|bank_account|mfs_account|transaction_id|recipient_ref)$",
    )
    query: str = Field(..., min_length=2, max_length=120)
    provider_code: Optional[str] = Field(default=None, max_length=64)
    provider_name: Optional[str] = Field(default=None, max_length=120)
    demo_mode: bool = True


def _recipient_ref_for(seed_text: str) -> str:
    digest = hashlib.sha256(seed_text.strip().lower().encode("utf-8")).hexdigest()[:10].upper()
    return f"RCP-{digest}"


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).isoformat()


def _record_search_history(
    db: Session,
    *,
    user_id: int,
    search_type: str,
    masked_identifier: str,
    recipient_ref_id: str,
    result_status: str,
    evidence_status: str,
    risk_score: Optional[float],
    risk_classification: Optional[str],
) -> RecipientSearchHistory:
    row = RecipientSearchHistory(
        user_id=user_id,
        search_type=search_type,
        masked_identifier=masked_identifier[:96],
        recipient_ref_id=recipient_ref_id[:64],
        result_status=result_status[:48],
        evidence_status=evidence_status[:48],
        risk_score=risk_score,
        risk_classification=risk_classification,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/lookup")
def unified_recipient_lookup(
    payload: UnifiedLookupRequest,
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    """
    Authorized multi-identifier recipient intelligence lookup supporting:
    phone | bank_account | mfs_account | transaction_id | recipient_ref
    """
    check_rate_limit(f"unified-lookup:{user.id}", max_requests=40, window_seconds=60)
    raw_q = payload.query.strip()
    if len(raw_q) < 2:
        raise HTTPException(status_code=400, detail="Enter a valid identifier to search.")

    id_type = payload.identifier_type
    now = _now_utc()
    tx_query = db.query(Transaction)
    if user.role != "admin":
        tx_query = tx_query.filter(Transaction.user_id == user.id)
    all_authorized_txs = tx_query.order_by(Transaction.tx_timestamp.desc()).all()

    matched_txs: List[Transaction] = []
    masked_id = mask_account(raw_q)
    masked_phone: Optional[str] = None
    masked_account: Optional[str] = None
    provider_label: Optional[str] = payload.provider_name
    demo_profile: Optional[Dict[str, Any]] = None
    demo_bank: Optional[Dict[str, Any]] = None
    recipient_ref_id = _recipient_ref_for(f"{id_type}:{raw_q}")
    holder_label: Optional[str] = None
    is_demo = False

    if id_type in ("phone", "mfs_account"):
        parsed = _normalize_bd_phone(raw_q)
        digits = re.sub(r"\D", "", raw_q)
        if len(digits) < 6:
            raise HTTPException(status_code=400, detail="Enter at least 6 digits for a valid phone or MFS number.")
        local = parsed["normalized_local"]
        last4 = digits[-4:]
        masked_id = mask_account(local if parsed["is_valid"] else digits)
        masked_phone = masked_id
        if id_type == "mfs_account":
            masked_account = masked_id
            provider_label = provider_label or (
                "bKash / Nagad / MFS" if parsed["is_valid"] else "MFS Wallet"
            )
        else:
            provider_label = provider_label or (parsed["operator"] if parsed["is_valid"] else None)

        recipient_ref_id = _recipient_ref_for(f"phone:{local}")
        demo_profile = CONSENTED_DEMO_PHONES.get(local) if payload.demo_mode else None
        if demo_profile:
            is_demo = True
            holder_label = f"{demo_profile['verified_name']} (DEMO DATA)"
            provider_label = demo_profile.get("provider") or provider_label

        matched_txs = [
            t
            for t in all_authorized_txs
            if (last4 and last4 in (t.recipient_account_masked or ""))
            or (
                demo_profile
                and demo_profile["verified_name"].lower() in (t.recipient_name or "").lower()
            )
        ]

    elif id_type == "bank_account":
        digits = re.sub(r"\D", "", raw_q)
        if len(digits) < 4:
            raise HTTPException(status_code=400, detail="Bank account number must contain at least 4 digits.")
        masked_id = mask_account(digits)
        masked_account = masked_id
        last4 = digits[-4:]
        recipient_ref_id = _recipient_ref_for(f"bank:{payload.provider_code or 'any'}:{digits}")
        demo_bank = DEMO_BANK_ACCOUNTS.get(digits) if payload.demo_mode else None
        if demo_bank:
            is_demo = True
            holder_label = f"{demo_bank['account_holder']} (DEMO DATA)"
            provider_label = provider_label or demo_bank.get("bank_code", "").replace("_", " ").title()

        matched_txs = [
            t
            for t in all_authorized_txs
            if last4 in (t.recipient_account_masked or "")
            and (
                not payload.provider_name
                or payload.provider_name.lower() in (t.dest_institution or t.source_institution or "").lower()
            )
        ]
        if matched_txs and not provider_label:
            provider_label = matched_txs[0].dest_institution or matched_txs[0].source_institution

    elif id_type == "transaction_id":
        masked_id = raw_q.upper() if len(raw_q) <= 28 else f"{raw_q[:12]}...{raw_q[-6:]}"
        matched_txs = [
            t
            for t in all_authorized_txs
            if t.tx_ref.lower() == raw_q.lower()
            or (raw_q.isdigit() and t.id == int(raw_q))
        ]
        if matched_txs:
            t0 = matched_txs[0]
            masked_account = t0.recipient_account_masked
            provider_label = t0.dest_institution or t0.source_institution
            holder_label = t0.recipient_name
            recipient_ref_id = _recipient_ref_for(f"tx_target:{t0.recipient_name}:{t0.recipient_account_masked}")

    elif id_type == "recipient_ref":
        norm_ref = raw_q.upper()
        masked_id = norm_ref
        recipient_ref_id = norm_ref
        hist = (
            db.query(RecipientSearchHistory)
            .filter(
                RecipientSearchHistory.user_id == user.id,
                RecipientSearchHistory.recipient_ref_id == norm_ref,
            )
            .order_by(RecipientSearchHistory.created_at.desc())
            .first()
        )
        matched_txs = [
            t
            for t in all_authorized_txs
            if _recipient_ref_for(f"tx_target:{t.recipient_name}:{t.recipient_account_masked}") == norm_ref
            or (hist and hist.masked_identifier and hist.masked_identifier[-4:] in (t.recipient_account_masked or ""))
        ]
        if matched_txs:
            t0 = matched_txs[0]
            masked_account = t0.recipient_account_masked
            provider_label = t0.dest_institution or t0.source_institution
            holder_label = t0.recipient_name

    # Gather linked risk assessments, alerts, devices, and incident references strictly from authorized DB records
    tx_ids = [t.id for t in matched_txs]
    assessments_by_tx: Dict[int, RiskAssessment] = {}
    if tx_ids:
        for ra in db.query(RiskAssessment).filter(RiskAssessment.transaction_id.in_(tx_ids)).all():
            assessments_by_tx[ra.transaction_id] = ra

    alerts_q = db.query(SecurityAlert)
    if user.role != "admin":
        alerts_q = alerts_q.filter(SecurityAlert.user_id == user.id)
    matched_alerts: List[SecurityAlert] = []
    if tx_ids:
        matched_alerts = (
            alerts_q.filter(SecurityAlert.transaction_id.in_(tx_ids))
            .order_by(SecurityAlert.created_at.desc())
            .all()
        )

    device_ids = sorted({t.device_id for t in matched_txs if t.device_id is not None})
    devices_by_id: Dict[int, Device] = {}
    if device_ids:
        for d in db.query(Device).filter(Device.id.in_(device_ids)).all():
            devices_by_id[d.id] = d

    associated_devices = []
    seen_dev_labels = set()
    for t in matched_txs:
        dev = devices_by_id.get(t.device_id) if t.device_id else None
        label = dev.device_name if dev else t.device_label
        if label and label not in seen_dev_labels:
            seen_dev_labels.add(label)
            associated_devices.append(
                {
                    "device_label": label,
                    "os": dev.os if dev else "Recorded on Transaction",
                    "browser": dev.browser if dev else "Client Session",
                    "trust_status": dev.trust_status if dev else "recorded",
                }
            )

    demo_tx_list = demo_profile.get("demo_transactions", []) if demo_profile else []
    recorded_count = len(matched_txs) + (len(demo_tx_list) if not matched_txs else 0)
    suspicious_user_txs = [
        t
        for t in matched_txs
        if t.risk_score >= 31
        or t.status in ("Auto-Rejected", "Rejected by User", "Flagged", "Pending Auto-Rejection")
    ]
    confirmed_fraud_count = sum(
        1
        for t in matched_txs
        if assessments_by_tx.get(t.id) and assessments_by_tx[t.id].human_decision == "Confirmed Fraud"
    )
    suspicious_count = len(suspicious_user_txs) + (
        sum(1 for dt in demo_tx_list if dt.get("risk_score", 0) >= 31) if not matched_txs else 0
    )

    alerts_count = len(matched_alerts) + (
        demo_profile["complaints"] if demo_profile else (demo_bank["complaints"] if demo_bank else 0)
    )

    # Determine honest Risk Score & Evidence Classification
    has_authorized_records = bool(matched_txs or matched_alerts)
    has_demo_records = bool(demo_profile or demo_bank)

    if confirmed_fraud_count > 0:
        evidence_status = "Verified Fraud Incident"
        result_status = "found_suspicious"
    elif suspicious_count > 0 or (demo_profile and demo_profile["risk_score"] >= 45) or (demo_bank and demo_bank["risk_score"] >= 45) or matched_alerts:
        evidence_status = "Suspicious Activity"
        result_status = "found_suspicious"
    elif has_authorized_records or has_demo_records:
        if demo_profile and demo_profile["risk_score"] < 30 and demo_profile["complaints"] == 0:
            evidence_status = "Unverified Report" if demo_profile["complaints"] > 0 else "No Recorded Information"
            result_status = "found_verified"
        elif demo_bank and demo_bank["risk_score"] < 30 and demo_bank["complaints"] == 0:
            evidence_status = "No Recorded Information"
            result_status = "found_verified"
        else:
            evidence_status = "Unverified Report"
            result_status = "unverified"
    else:
        evidence_status = "No Recorded Information"
        result_status = "insufficient_info"

    candidate_scores = [t.risk_score for t in matched_txs]
    if demo_profile:
        candidate_scores.append(float(demo_profile["risk_score"]))
    if demo_bank:
        candidate_scores.append(float(demo_bank["risk_score"]))

    if candidate_scores:
        risk_score = round(max(candidate_scores), 1)
    else:
        risk_score = 0.0

    risk_classification = classify_risk(risk_score)
    critical_warning = risk_score >= 80.0

    # Activity bounds from actual records
    timestamps: List[datetime] = []
    for t in matched_txs:
        ts = t.tx_timestamp if t.tx_timestamp.tzinfo else t.tx_timestamp.replace(tzinfo=timezone.utc)
        timestamps.append(ts)
    if not timestamps and demo_tx_list:
        for dt in demo_tx_list:
            timestamps.append(now - timedelta(days=dt["days_ago"], hours=2))

    first_activity_at = _iso_utc(min(timestamps)) if timestamps else None
    recent_activity_at = _iso_utc(max(timestamps)) if timestamps else None

    related_incidents = [t.tx_ref for t in matched_txs[:10]] + [f"ALERT-{a.id}" for a in matched_alerts[:5]]

    # Build transparent Risk Factors & Explanation
    risk_factors: List[Dict[str, Any]] = []
    for t in matched_txs[:5]:
        ra = assessments_by_tx.get(t.id)
        if ra:
            try:
                feats = json.loads(ra.feature_explanations_json or "[]")
                for feat in feats[:3]:
                    risk_factors.append(
                        {
                            "factor": feat.get("label") or feat.get("feature") or "Transaction Risk Signal",
                            "score": float(feat.get("contribution_points") or 0),
                            "severity": feat.get("severity") or ("high" if t.risk_score >= 80 else "medium"),
                            "explanation": feat.get("explanation") or ra.agent_rationale,
                            "tx_ref": t.tx_ref,
                            "timestamp": _iso_utc(t.tx_timestamp),
                            "source": "Database Risk Assessment",
                        }
                    )
            except Exception:
                pass
    if demo_profile:
        for ind in demo_profile.get("scam_indicators", []):
            risk_factors.append(
                {
                    "factor": "Demo Watchlist Indicator (DEMO DATA)",
                    "score": float(demo_profile["risk_score"]),
                    "severity": "high" if demo_profile["risk_score"] >= 80 else "medium",
                    "explanation": ind,
                    "tx_ref": None,
                    "timestamp": _iso_utc(now),
                    "source": "DEMO DATA",
                }
            )
    if demo_bank:
        for ind in demo_bank.get("indicators", []):
            risk_factors.append(
                {
                    "factor": "Account Registry Signal (DEMO DATA)",
                    "score": float(demo_bank["risk_score"]),
                    "severity": "high" if demo_bank["risk_score"] >= 80 else "low",
                    "explanation": ind,
                    "tx_ref": None,
                    "timestamp": _iso_utc(now),
                    "source": "DEMO DATA",
                }
            )

    if not risk_factors and (has_authorized_records or has_demo_records):
        risk_factors.append(
            {
                "factor": "Authorized Ledger Baseline Check",
                "score": risk_score,
                "severity": "high" if critical_warning else ("medium" if risk_score >= 31 else "low"),
                "explanation": f"Evaluated {recorded_count} recorded transaction(s) with {suspicious_count} flagged event(s).",
                "tx_ref": matched_txs[0].tx_ref if matched_txs else None,
                "timestamp": recent_activity_at or _iso_utc(now),
                "source": "FraudShield Ledger",
            }
        )

    if result_status == "insufficient_info":
        explanation = (
            "Insufficient Information: No verified transactions, fraud alerts, or authorized recipient records exist for this identifier in your FraudShield account."
        )
        precautions = [
            "Insufficient history does not imply safety — verify recipient identity through an independent official channel before sending funds.",
            "Never share banking passwords, MFS PINs, OTPs, or card CVVs.",
        ]
    elif critical_warning:
        explanation = (
            f"Critical Risk ({risk_score:.0f}%): Recorded indicators show severe anomaly/suspicious signals ({suspicious_count} flagged transaction(s), {alerts_count} recorded alert/report(s)). Automated scoring classifies this target under Critical Risk (80–100%)."
        )
        precautions = [
            "Do NOT transfer funds or release goods without verified in-person or bank-confirmed clearance.",
            "Preserve records and download a Fraud Incident Report (PDF) if you experienced an unauthorized or deceptive request.",
            "Report suspected financial fraud directly to your bank/MFS helpline and relevant authorities with original payment receipts.",
        ]
    else:
        explanation = (
            f"Normal / Review Risk ({risk_score:.0f}%): {recorded_count} recorded transaction(s) and {alerts_count} recorded alert(s) found. Always distinguish automated risk scoring from verified financial crime findings."
        )
        precautions = [
            "Verify recipient name and institution details carefully before confirming any transfer.",
            "Review supporting transaction timestamps and retain your transaction reference.",
        ]

    supporting_transactions = [
        {
            "transaction_id": t.id,
            "tx_ref": t.tx_ref,
            "timestamp": _iso_utc(t.tx_timestamp),
            "amount": t.amount,
            "currency": t.currency,
            "tx_type": t.tx_type,
            "provider": t.dest_institution or t.source_institution,
            "recipient_masked": t.recipient_account_masked,
            "recipient_name": t.recipient_name,
            "status": t.status,
            "risk_score": t.risk_score,
            "risk_classification": classify_risk(t.risk_score),
            "human_decision": assessments_by_tx[t.id].human_decision if t.id in assessments_by_tx else None,
            "data_origin": "DEMO DATA" if t.is_demo_data else "USER_AUTHORIZED_LEDGER",
        }
        for t in matched_txs[:25]
    ]

    supporting_alerts = [
        {
            "alert_id": a.id,
            "severity": a.severity,
            "title": a.title,
            "description": a.description,
            "status": a.status,
            "transaction_id": a.transaction_id,
            "created_at": _iso_utc(a.created_at),
        }
        for a in matched_alerts[:15]
    ]

    # Eligibility for Fraud Incident PDF generation (requires real authorized records in user's DB)
    primary_tx = suspicious_user_txs[0] if suspicious_user_txs else (matched_txs[0] if matched_txs else None)
    primary_alert = matched_alerts[0] if matched_alerts else None
    pdf_eligible = bool(primary_tx or primary_alert)
    pdf_reason = (
        "Authorized incident evidence available for PDF report generation."
        if pdf_eligible
        else "Insufficient database incident records for this recipient to generate a Fraud Incident PDF."
    )

    _record_search_history(
        db,
        user_id=user.id,
        search_type=id_type,
        masked_identifier=masked_id,
        recipient_ref_id=recipient_ref_id,
        result_status=result_status,
        evidence_status=evidence_status,
        risk_score=risk_score if (has_authorized_records or has_demo_records) else None,
        risk_classification=risk_classification if (has_authorized_records or has_demo_records) else None,
    )

    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="RECIPIENT_UNIFIED_LOOKUP",
        resource_type=f"recipient:{id_type}",
        resource_id=masked_id,
        details={"recipient_ref_id": recipient_ref_id, "result_status": result_status, "risk_score": risk_score},
    )

    return {
        "search_type": id_type,
        "masked_identifier": masked_id,
        "recipient_ref_id": recipient_ref_id,
        "result_status": result_status,
        "insufficient_information": result_status == "insufficient_info",
        "is_demo_data": is_demo and not matched_txs,
        "profile": {
            "recipient_ref_id": recipient_ref_id,
            "masked_phone": masked_phone or "Not Available",
            "masked_account": masked_account or "Not Available",
            "financial_provider": provider_label or "Insufficient Information",
            "account_holder_label": holder_label or ("Insufficient Information" if not has_authorized_records else matched_txs[0].recipient_name),
            "recorded_transactions_count": recorded_count,
            "suspicious_transactions_count": suspicious_count,
            "previous_alerts_count": alerts_count,
            "first_activity_at": first_activity_at,
            "recent_activity_at": recent_activity_at,
            "associated_devices": associated_devices,
            "related_incident_refs": related_incidents,
        },
        "risk_analysis": {
            "risk_score": risk_score,
            "risk_classification": risk_classification,
            "critical_warning": critical_warning,
            "evidence_status": evidence_status,
            "explanation": explanation,
            "risk_factors": risk_factors,
            "recommended_precautions": precautions,
        },
        "supporting_transactions": supporting_transactions,
        "supporting_alerts": supporting_alerts,
        "pdf_report_eligibility": {
            "eligible": pdf_eligible,
            "reason": pdf_reason,
            "primary_transaction_id": primary_tx.id if primary_tx else None,
            "primary_tx_ref": primary_tx.tx_ref if primary_tx else None,
            "primary_alert_id": primary_alert.id if primary_alert else None,
        },
    }


@router.get("/history")
def list_recipient_search_history(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(RecipientSearchHistory)
        .filter(RecipientSearchHistory.user_id == user.id)
        .order_by(RecipientSearchHistory.created_at.desc(), RecipientSearchHistory.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "search_type": r.search_type,
                "masked_identifier": r.masked_identifier,
                "recipient_ref_id": r.recipient_ref_id,
                "result_status": r.result_status,
                "evidence_status": r.evidence_status,
                "risk_score": r.risk_score,
                "risk_classification": r.risk_classification,
                "created_at": _iso_utc(r.created_at),
            }
            for r in rows
        ]
    }


@router.delete("/history")
def clear_recipient_search_history(
    user: User = Depends(get_current_user),
    _=Depends(verify_csrf_if_cookie_auth),
    db: Session = Depends(get_db),
):
    deleted = (
        db.query(RecipientSearchHistory)
        .filter(RecipientSearchHistory.user_id == user.id)
        .delete()
    )
    db.commit()
    write_audit_log(
        db,
        user_id=user.id,
        actor_email=user.email,
        action="RECIPIENT_SEARCH_HISTORY_CLEARED",
        resource_type="recipient_search_history",
        details={"deleted_count": deleted},
    )
    return {"deleted_count": deleted, "message": "Recipient search history cleared."}
