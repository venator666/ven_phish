import asyncio
import os
from pathlib import Path

from app.config import settings
from app.services.logging import error, info

# project root = parent of the app/ package
_ROOT = Path(__file__).resolve().parents[2]


def _resolve_script() -> str:
    p = Path(settings.WA_SERVICE_PATH)
    if not p.is_absolute():
        p = _ROOT / p
    return str((p / "index.js").resolve())


def _mask(phone: str) -> str:
    return phone[-4:].rjust(len(phone), "*") if phone else ""


async def trigger_otp(phone: str) -> str:
    script = _resolve_script()
    node_bin = os.environ.get("WA_NODE_BIN", "node")
    try:
        proc = await asyncio.create_subprocess_exec(
            node_bin, script, f"--phone={phone}",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        error("wa trigger failed: node binary not found", extra={"node": node_bin, "script": script})
        return "failed"
    except Exception as e:  # pragma: no cover - defensive
        error("wa trigger failed: cannot start process", extra={"err": str(e)})
        return "failed"

    try:
        # 35s > the script's internal 25s timeout, so the child always exits first.
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=35)
    except asyncio.TimeoutError:
        proc.kill()
        try:
            await proc.wait()
        except Exception:  # pragma: no cover
            pass
        error("wa trigger failed: timeout", extra={"phone": _mask(phone)})
        return "failed"

    out = stdout.decode(errors="replace").strip()
    err = stderr.decode(errors="replace").strip()
    code = proc.returncode
    info(
        "wa trigger finished",
        extra={"phone": _mask(phone), "returncode": code, "stdout": out, "stderr": err},
    )

    if code == 0:
        return "sent"
    if code == 2:
        return "rate_limited"
    error("wa trigger failed", extra={"returncode": code, "stdout": out, "stderr": err})
    return "failed"
