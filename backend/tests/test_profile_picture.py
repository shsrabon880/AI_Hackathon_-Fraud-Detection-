from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace

from fastapi import HTTPException, UploadFile
from PIL import Image
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import Headers

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.v1.auth import (  # noqa: E402
    delete_profile_picture,
    get_me,
    get_public_avatar,
    upload_or_update_profile_picture,
)
from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.database import Base  # noqa: E402
from app.models.models import ObjectArtifact, User  # noqa: E402
from app.services.cache_store import _LOCK, _RATE_BUCKETS  # noqa: E402


def _make_image_bytes(
    fmt: str = "PNG",
    size: tuple[int, int] = (240, 180),
    color: tuple[int, int, int] = (90, 45, 200),
) -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", size, color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_upload(filename: str, payload: bytes, content_type: str) -> UploadFile:
    return UploadFile(
        file=BytesIO(payload),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


def _dummy_request(host: str = "127.0.0.1"):
    return SimpleNamespace(client=SimpleNamespace(host=host))


@pytest.fixture()
def avatar_env(tmp_path):
    db_file = tmp_path / "avatar_test.db"
    storage_dir = tmp_path / "object_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSession()
    u1 = User(
        user_code="USR-AVT-1",
        full_name="Srabon Rahman",
        email="srabon_avt@finsphere.ai",
        password_hash=hash_password("StrongPass#2026"),
        role="user",
        status="active",
        email_verified=True,
    )
    u2 = User(
        user_code="USR-AVT-2",
        full_name="Other User",
        email="other_avt@finsphere.ai",
        password_hash=hash_password("StrongPass#2026"),
        role="user",
        status="active",
        email_verified=True,
    )
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)

    settings = get_settings()
    prev_storage_dir = settings.LOCAL_OBJECT_STORAGE_DIR
    settings.LOCAL_OBJECT_STORAGE_DIR = str(storage_dir)
    with _LOCK:
        _RATE_BUCKETS.clear()

    try:
        yield {"db": db, "storage_dir": storage_dir, "u1": u1, "u2": u2}
    finally:
        db.close()
        settings.LOCAL_OBJECT_STORAGE_DIR = prev_storage_dir
        engine.dispose()


def test_avatar_upload_persist_replace_remove_and_isolation(avatar_env):
    db = avatar_env["db"]
    u1: User = avatar_env["u1"]
    u2: User = avatar_env["u2"]
    req = _dummy_request()

    # 1. Valid PNG upload with malicious path traversal filename -> sanitized to opaque token
    png_bytes = _make_image_bytes("PNG")
    res1 = upload_or_update_profile_picture(
        request=req,
        file=_make_upload("../../etc/passwd.png", png_bytes, "image/png"),
        user=u1,
        _=None,
        db=db,
    )
    avatar_url_1 = res1["avatar_url"]
    assert avatar_url_1.startswith("/api/v1/auth/avatar/avt_")
    assert "srabon" not in avatar_url_1
    assert "passwd" not in avatar_url_1
    assert res1["user"].avatar_url == avatar_url_1

    # 2. Persists across /me & public opaque avatar retrieval works
    me1 = get_me(user=u1, db=db)
    assert me1.avatar_url == avatar_url_1
    token_1 = avatar_url_1.split("/avatar/")[1].split("?")[0]
    img_resp = get_public_avatar(token_1, db=db)
    assert img_resp.status_code == 200
    assert img_resp.media_type in ("image/webp", "image/png")
    assert len(img_resp.body) > 100

    # 3. Reject oversized (> 5 MB) file without harming existing avatar
    too_big = b"A" * (5 * 1024 * 1024 + 128)
    with pytest.raises(HTTPException) as exc_big:
        upload_or_update_profile_picture(
            request=req,
            file=_make_upload("huge.png", too_big, "image/png"),
            user=u1,
            _=None,
            db=db,
        )
    assert exc_big.value.status_code == 413

    # 4. Reject SVG / HTML payload disguised as PNG & wrong extension
    with pytest.raises(HTTPException) as exc_fake:
        upload_or_update_profile_picture(
            request=req,
            file=_make_upload("evil.png", b"<svg><script>alert(1)</script></svg>", "image/png"),
            user=u1,
            _=None,
            db=db,
        )
    assert exc_fake.value.status_code == 400

    with pytest.raises(HTTPException) as exc_svg:
        upload_or_update_profile_picture(
            request=req,
            file=_make_upload("bad.svg", b"<svg></svg>", "image/svg+xml"),
            user=u1,
            _=None,
            db=db,
        )
    assert exc_svg.value.status_code == 400

    # Existing u1 avatar still intact after failed uploads
    assert get_public_avatar(token_1, db=db).status_code == 200

    # 5. Cross-user isolation: user 2 upload & delete leaves user 1 untouched
    jpg_bytes = _make_image_bytes("JPEG", color=(220, 40, 80))
    res2 = upload_or_update_profile_picture(
        request=req,
        file=_make_upload("u2.jpg", jpg_bytes, "image/jpeg"),
        user=u2,
        _=None,
        db=db,
    )
    assert res2["avatar_url"] != avatar_url_1
    del2 = delete_profile_picture(request=req, user=u2, _=None, db=db)
    assert del2["avatar_url"] is None
    assert get_public_avatar(token_1, db=db).status_code == 200

    # 6. Replace user 1 avatar with WebP -> old token returns 404 and old file purged
    webp_bytes = _make_image_bytes("WEBP", color=(20, 180, 120))
    res1_new = upload_or_update_profile_picture(
        request=req,
        file=_make_upload("new.webp", webp_bytes, "image/webp"),
        user=u1,
        _=None,
        db=db,
    )
    avatar_url_new = res1_new["avatar_url"]
    token_new = avatar_url_new.split("/avatar/")[1].split("?")[0]
    assert token_new != token_1
    with pytest.raises(HTTPException) as exc_old:
        get_public_avatar(token_1, db=db)
    assert exc_old.value.status_code == 404
    assert get_public_avatar(token_new, db=db).status_code == 200

    # 7. Remove user 1 avatar -> cleared in profile, 404 on endpoint, 0 artifacts remaining
    del1 = delete_profile_picture(request=req, user=u1, _=None, db=db)
    assert del1["avatar_url"] is None
    assert get_me(user=u1, db=db).avatar_url is None
    with pytest.raises(HTTPException) as exc_removed:
        get_public_avatar(token_new, db=db)
    assert exc_removed.value.status_code == 404
    assert db.query(ObjectArtifact).count() == 0
