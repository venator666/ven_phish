"""End-to-end smoke check for VenPhish.

Run: python scripts/e2e_check.py
Requires the server to be running (bash scripts/start.sh) and .env filled.
Checks: health, dashboard auth, clone serving, session -> order -> otp capture
flow, camshot upload, event persistence, and a live Telegram alert.
"""
from __future__ import annotations

import base64
import os
import sys

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings  # noqa: E402

BASE = f"http://localhost:{settings.APP_PORT}"
ADMIN = f"http://{settings.ADMIN_HOST}:{settings.ADMIN_PORT}"
AUTH = (settings.DASHBOARD_USER, settings.DASHBOARD_PASS)

passed: list[str] = []
failed: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    (passed if cond else failed).append(name)
    print(f"{'PASS' if cond else 'FAIL'}  {name}{'  ' + detail if detail else ''}")


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=15.0, follow_redirects=False) as c, \
            httpx.Client(base_url=ADMIN, timeout=15.0, follow_redirects=False) as admin:
        r = c.get("/health")
        check("health", r.status_code == 200 and r.json().get("ok") is True, r.text[:80])

        r = c.get("/")
        check("clone index", r.status_code == 200 and "<html" in r.text.lower())

        r = admin.get("/")
        check("admin root redirects to dashboard", r.status_code == 303 and r.headers.get("location") == "/dashboard", r.headers.get("location", ""))

        r = admin.get("/dashboard")
        check("dashboard 401 without auth", r.status_code == 401)

        r = admin.get("/dashboard", auth=AUTH)
        check("dashboard 200 with auth", r.status_code == 200, r.text[:80])

        r = c.post("/api/session")
        sid = r.json().get("session_id", "") if r.status_code == 200 else ""
        check("session created", bool(sid), sid[:8])

        r = c.post("/api/order", json={
            "session_id": sid,
            "name": "E2E Check",
            "wa_number": "081234567890",
            "address": "Jl. E2E No. 1, Jakarta",
            "email": "e2e@example.com",
            "product": "e2e",
        })
        check("order submitted", r.status_code == 200, r.text[:80])

        r = c.post("/api/capture/gps", json={
            "session_id": sid, "lat": -6.2, "lng": 106.8, "accuracy": 10, "source": "gps",
        })
        check("gps captured", r.status_code == 200, r.text[:80])

        r = c.post(
            "/api/capture/cam",
            data={"session_id": sid},
            files={"file": ("cam.jpg", b"\xff\xd8\xff\xe0e2e", "image/jpeg")},
        )
        check("camshot uploaded", r.status_code == 200, r.text[:80])

        r = c.post("/api/otp/capture", json={"session_id": sid, "code": "123456"})
        check("otp captured", r.status_code == 200, r.text[:80])

        r = admin.get(f"/dashboard/session/{sid}", auth=AUTH)
        check("session detail renders", r.status_code == 200 and "/data/camshots/" in r.text)

        r = admin.get("/dashboard", auth=AUTH)
        check("dashboard lists session", sid[:8] in r.text)
        check("dashboard shows WA", "+6281234567890" in r.text)
        check("dashboard shows OTP", "123456" in r.text)
        if "+6281234567890" not in r.text:
            row = [ln.strip() for ln in r.text.splitlines() if sid[:8] in ln]
            print("   row html:", row[:1])

    token = base64.b64encode(f"{settings.DASHBOARD_USER}:{settings.DASHBOARD_PASS}".encode()).decode()
    check("ws token generated", bool(token))

    if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
        r = httpx.post(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": "VenPhish: E2E check"},
            timeout=15.0,
        )
        ok = r.status_code == 200 and r.json().get("ok") is True
        check("telegram alert sent", ok, "" if ok else r.text[:120])
    else:
        check("telegram alert sent", False, "TELEGRAM_BOT_TOKEN/CHAT_ID kosong")

    print(f"\n{len(passed)} passed, {len(failed)} failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
