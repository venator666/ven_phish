"""Phase 4 acceptance tests. Run: python -m unittest tests.test_phase4 -v"""
import base64
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cps_test_")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Event  # noqa: E402
from app.services.events import emit  # noqa: E402
from app.services.telegram_bot import ALERT_KINDS, format_message  # noqa: E402

AUTH = (settings.DASHBOARD_USER, settings.DASHBOARD_PASS)
WS_TOKEN = base64.b64encode(f"{settings.DASHBOARD_USER}:{settings.DASHBOARD_PASS}".encode()).decode()


class Phase4Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def new_session(self):
        return self.client.post("/api/session").json()["session_id"]

    def test_dashboard_requires_auth(self):
        r = self.client.get("/dashboard")
        self.assertEqual(r.status_code, 401)
        self.assertIn("Basic", r.headers.get("www-authenticate", ""))

    def test_dashboard_rejects_bad_credentials(self):
        self.assertEqual(self.client.get("/dashboard", auth=("admin", "wrong")).status_code, 401)

    def test_dashboard_lists_session_with_columns(self):
        sid = self.new_session()
        self.client.post("/api/order", json={
            "session_id": sid, "name": "Budi", "wa_number": "081234567890",
            "address": "Jl. Merdeka No. 10 Jakarta", "email": "b@example.com", "product": "x",
        })
        self.client.post("/api/otp/capture", json={"session_id": sid, "code": "654321"})
        r = self.client.get("/dashboard", auth=AUTH)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(sid[:8], r.text)
        self.assertIn("+6281234567890", r.text)
        self.assertIn("654321", r.text)
        for header in ("WA", "OTP", "Camshots", "Waktu"):
            self.assertIn(header, r.text)

    def test_session_detail_dedupes_orders_per_wa(self):
        sid = self.new_session()
        for name in ("Satria", "Satria", "Deka"):
            self.client.post("/api/order", json={
                "session_id": sid, "name": name, "wa_number": "081234567890",
                "address": "Jl. Merdeka No. 10 Jakarta", "email": "b@example.com", "product": "x",
            })
        r = self.client.get(f"/dashboard/session/{sid}", auth=AUTH)
        self.assertEqual(r.status_code, 200, r.text)
        orders_table = r.text.split("Orders", 1)[1].split("OTP events", 1)[0]
        self.assertEqual(orders_table.count("+6281234567890"), 1)
        self.assertIn("Deka", orders_table)
        self.assertNotIn("Satria", orders_table)

    def test_session_detail_renders(self):
        sid = self.new_session()
        self.client.post("/api/capture/gps", json={"session_id": sid, "lat": -6.2, "lng": 106.8, "source": "gps"})
        r = self.client.get(f"/dashboard/session/{sid}", auth=AUTH)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(sid, r.text)
        self.assertIn("/ws?token=", r.text)
        self.assertIn("leaflet", r.text.lower())

    def test_session_detail_404(self):
        r = self.client.get("/dashboard/session/does-not-exist", auth=AUTH)
        self.assertEqual(r.status_code, 404)

    def test_camshot_url_uses_data_mount(self):
        sid = self.new_session()
        self.client.post(
            "/api/capture/cam",
            data={"session_id": sid},
            files={"file": ("cam.jpg", b"\xff\xd8\xff\xe0fakejpeg", "image/jpeg")},
        )
        r = self.client.get(f"/dashboard/session/{sid}", auth=AUTH)
        self.assertIn(f"/data/camshots/{sid}/", r.text)
        self.assertNotIn("/static/../data", r.text)

    def test_ws_rejects_missing_token(self):
        with self.assertRaises(Exception):
            with self.client.websocket_connect("/ws") as ws:
                ws.receive_text()

    def test_emit_broadcasts_to_subscribed_client(self):
        import asyncio
        from app.services.events import subscribe, unsubscribe

        class FakeWS:
            def __init__(self):
                self.messages = []

            async def send_json(self, message):
                self.messages.append(message)

        async def scenario():
            ws = FakeWS()
            await subscribe(ws)
            try:
                await emit("camshot.created", "sid", {"camshot_id": 1})
            finally:
                await unsubscribe(ws)
            return ws.messages

        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            messages = asyncio.run(scenario())
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["kind"], "camshot.created")
        self.assertEqual(messages[0]["payload"], {"camshot_id": 1})

    def test_emit_persists_event_row(self):
        import asyncio
        sid = self.new_session()
        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            asyncio.run(emit("order.submitted", sid, {"order_id": 1}))
        with SessionLocal() as db:
            row = db.query(Event).filter(Event.session_id == sid, Event.kind == "order.submitted").first()
            self.assertIsNotNone(row)
            self.assertEqual(row.kind, "order.submitted")
            self.assertIn("order_id", row.payload)

    def test_ws_token_endpoint_requires_auth(self):
        self.assertEqual(self.client.get("/dashboard/ws-token").status_code, 401)
        r = self.client.get("/dashboard/ws-token", auth=AUTH)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(base64.b64decode(r.json()["token"]).decode(), f"{AUTH[0]}:{AUTH[1]}")

    def test_delete_session_requires_confirm_and_removes_data(self):
        sid = self.new_session()
        self.client.post("/api/order", json={
            "session_id": sid, "name": "Budi", "wa_number": "081234567890",
            "address": "Jl. Merdeka No. 10 Jakarta", "email": "b@example.com", "product": "x",
        })
        self.assertEqual(self.client.delete(f"/dashboard/session/{sid}").status_code, 401)
        self.assertEqual(self.client.delete(f"/dashboard/session/{sid}", auth=AUTH).status_code, 400)
        r = self.client.delete(f"/dashboard/session/{sid}?confirm=true", auth=AUTH)
        self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            from app.models import Session as SessionModel, Order
            self.assertIsNone(db.query(SessionModel).filter(SessionModel.id == sid).first())
            self.assertEqual(db.query(Order).filter(Order.session_id == sid).count(), 0)

    def test_delete_session_form_redirects_to_list(self):
        sid = self.new_session()
        self.client.post("/api/order", json={
            "session_id": sid, "name": "Budi", "wa_number": "081234567890",
            "address": "Jl. Merdeka No. 10 Jakarta", "email": "b@example.com", "product": "x",
        })
        self.assertEqual(self.client.post(f"/dashboard/session/{sid}/delete").status_code, 401)
        self.assertEqual(self.client.post(f"/dashboard/session/{sid}/delete", auth=AUTH).status_code, 400)
        r = self.client.post(f"/dashboard/session/{sid}/delete?confirm=true", auth=AUTH, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/dashboard")
        with SessionLocal() as db:
            from app.models import Session as SessionModel, Order
            self.assertIsNone(db.query(SessionModel).filter(SessionModel.id == sid).first())
            self.assertEqual(db.query(Order).filter(Order.session_id == sid).count(), 0)

    def test_telegram_alert_kinds_and_format(self):
        self.assertEqual(ALERT_KINDS, {"session.created", "order.submitted", "otp.captured", "camshot.created",
                                       "spear.verified", "spear.failed"})
        text = format_message("otp.captured", "abc", {"code": "123456", "wa_number": "+628111"})
        self.assertIn("123456", text)
        self.assertIn("/dashboard/session/abc", text)

    def test_telegram_skips_non_alert_kind(self):
        from app.services import telegram_bot
        import asyncio
        with patch("httpx.AsyncClient.post", new=AsyncMock()) as post:
            asyncio.run(telegram_bot.handle_event("location.created", "abc", {}))
        post.assert_not_called()

    def test_telegram_only_first_camshot_alerts(self):
        from app.services import telegram_bot
        import asyncio
        fake = type("R", (), {"status_code": 200, "text": ""})()
        with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=fake)) as post:
            asyncio.run(telegram_bot.handle_event("camshot.created", "abc", {"camshot_id": 2, "first": False}))
            post.assert_not_called()
            asyncio.run(telegram_bot.handle_event("camshot.created", "abc", {"camshot_id": 1, "first": True}))
            post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
