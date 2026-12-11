import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = BACKEND_ROOT / "scripts" / "verify_persistence.py"


def test_registration_and_data_survive_backend_restart():
    """Run the two-process end-to-end persistence verification.

    The script registers two users, verifies OTP, logs out, simulates session
    expiry and a browser restart, then launches a second Python process against
    the same database to prove accounts survive a real backend restart.
    """
    with tempfile.TemporaryDirectory(prefix="fs-persist-") as tmp:
        env = dict(os.environ)
        env["FS_PERSIST_DB"] = str(Path(tmp) / "persistence.db")
        env["FS_PERSIST_CREDS"] = str(Path(tmp) / "persistence.json")
        env["FS_PERSIST_PHASE"] = "seed"
        env["ENVIRONMENT"] = "development"
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=str(BACKEND_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=600,
        )
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    assert result.returncode == 0, output[-6000:]
    assert "PHASE 1 RESULT: ALL PASS" in output
    assert "PHASE 2 RESULT: ALL PASS" in output
