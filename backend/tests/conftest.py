import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Point the shared SQLAlchemy engine at a dedicated test database before any
# test module imports app.db.database. Without this, whichever test module is
# collected first decides the database for the whole session, and older modules
# can accidentally run against the development database.
os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_ROOT / 'test_suite.db').as_posix()}"

from app.services import cache_store  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limit_buckets():
    """Keep sliding-window rate limits isolated per test function while still enforcing limits inside each test."""
    with cache_store._LOCK:
        cache_store._RATE_BUCKETS.clear()
    yield
    with cache_store._LOCK:
        cache_store._RATE_BUCKETS.clear()
