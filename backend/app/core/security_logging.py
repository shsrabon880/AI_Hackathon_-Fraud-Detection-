"""Centralized server-side security logging with automatic PII and secret redaction."""

import logging
import re

_EMAIL_RX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_BEARER_RX = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_JWT_RX = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_API_KEY_RX = re.compile(r"\b(sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{12,}|xkeysib-[A-Za-z0-9_-]{12,}|re_[A-Za-z0-9_-]{12,})\b")
_SECRET_KV_RX = re.compile(
    r"((?:password|passwd|secret|token|otp|pin|cvv|api_key|secret_key)\s*[=:]\s*)([^\s,;\"'}]+)",
    re.IGNORECASE,
)


def redact_sensitive_text(value: str) -> str:
    """Strip emails, JWTs, bearer headers, API keys, and credential pairs from log strings."""
    if not value:
        return ""
    masked = _BEARER_RX.sub(r"\1[REDACTED]", value)
    masked = _JWT_RX.sub("[REDACTED_JWT]", masked)
    masked = _API_KEY_RX.sub("[REDACTED_KEY]", masked)
    masked = _SECRET_KV_RX.sub(r"\1[REDACTED]", masked)
    masked = _EMAIL_RX.sub("[REDACTED_EMAIL]", masked)
    return masked


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            record.msg = redact_sensitive_text(msg)
            record.args = ()
        except Exception:
            pass
        return True


def get_security_logger(name: str = "fraudshield.security") -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactingFilter) for f in logger.filters):
        logger.addFilter(RedactingFilter())
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
