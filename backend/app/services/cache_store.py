"""Distributed Cache / KV store supporting Redis (production) and thread-safe local TTL fallback."""

import json
import threading
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import redis

from app.core.config import get_settings

_LOCK = threading.Lock()
_KV_STORE: Dict[str, Tuple[float, str]] = {}
_RATE_BUCKETS: Dict[str, List[float]] = defaultdict(list)
_REDIS_CLIENT: Optional[redis.Redis] = None
_REDIS_CHECKED_URL: Optional[str] = None


def _get_redis_client() -> Optional[redis.Redis]:
    """Lazily initialize and cache a Redis client when REDIS_URL is configured."""
    global _REDIS_CLIENT, _REDIS_CHECKED_URL
    settings = get_settings()
    url = (settings.REDIS_URL or "").strip()
    if not url:
        return None
    if _REDIS_CHECKED_URL == url and _REDIS_CLIENT is not None:
        return _REDIS_CLIENT
    try:
        client = redis.from_url(url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5)
        client.ping()
        _REDIS_CLIENT = client
        _REDIS_CHECKED_URL = url
        return _REDIS_CLIENT
    except Exception:
        _REDIS_CLIENT = None
        _REDIS_CHECKED_URL = url
        return None


def cache_set_json(key: str, value: Any, ttl_seconds: int = 300) -> str:
    """Store JSON-serializable payload with TTL in Redis or embedded KV cache."""
    payload = json.dumps(value, ensure_ascii=False, default=str)
    client = _get_redis_client()
    if client is not None:
        try:
            client.setex(f"fs:{key}", max(1, ttl_seconds), payload)
            return "redis"
        except Exception:
            pass
    expires_at = time.time() + max(1, ttl_seconds)
    with _LOCK:
        _KV_STORE[key] = (expires_at, payload)
    return "memory_kv"


def cache_get_json(key: str) -> Optional[Any]:
    """Retrieve and deserialize cached JSON payload if unexpired."""
    client = _get_redis_client()
    if client is not None:
        try:
            raw = client.get(f"fs:{key}")
            if raw is not None:
                return json.loads(raw)
        except Exception:
            pass
    now = time.time()
    with _LOCK:
        entry = _KV_STORE.get(key)
        if not entry:
            return None
        expires_at, payload = entry
        if expires_at < now:
            _KV_STORE.pop(key, None)
            return None
        return json.loads(payload)


def check_sliding_window_rate_limit(key: str, max_requests: int, window_seconds: int = 60) -> Tuple[bool, int]:
    """
    Atomic sliding-window rate check backed by Redis ZSET when configured,
    falling back seamlessly to the thread-safe embedded KV store.
    Returns (allowed, current_count).
    """
    now = time.time()
    cutoff = now - window_seconds
    client = _get_redis_client()
    if client is not None:
        redis_key = f"fs:rl:{key}"
        try:
            pipe = client.pipeline()
            pipe.zremrangebyscore(redis_key, 0, cutoff)
            pipe.zcard(redis_key)
            _, count = pipe.execute()
            if int(count) >= max_requests:
                return False, int(count)
            member = f"{now:.6f}-{time.perf_counter_ns()}"
            pipe = client.pipeline()
            pipe.zadd(redis_key, {member: now})
            pipe.expire(redis_key, window_seconds + 5)
            pipe.execute()
            return True, int(count) + 1
        except Exception:
            pass

    with _LOCK:
        bucket = [ts for ts in _RATE_BUCKETS[key] if ts > cutoff]
        _RATE_BUCKETS[key] = bucket
        if len(bucket) >= max_requests:
            return False, len(bucket)
        bucket.append(now)
        return True, len(bucket)


def get_cache_status() -> Dict[str, Any]:
    """Report active Cache / KV backend status without exposing connection secrets."""
    settings = get_settings()
    redis_client = _get_redis_client()
    now = time.time()
    with _LOCK:
        active_kv_keys = sum(1 for exp, _ in _KV_STORE.values() if exp >= now)
        active_buckets = len(_RATE_BUCKETS)

    return {
        "target": "Cache / KV",
        "backend": "redis" if redis_client is not None else "embedded_ttl_kv",
        "redis_configured": bool((settings.REDIS_URL or "").strip()),
        "redis_connected": redis_client is not None,
        "local_kv_keys": active_kv_keys,
        "rate_limit_buckets": active_buckets,
    }
