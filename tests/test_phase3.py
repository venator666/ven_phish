"""Phase 3 acceptance tests. Run: python -m unittest tests.test_phase3 -v"""
import os
import tempfile
import unittest
import uuid
from unittest.mock import AsyncMock, patch

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cps_test_")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Session as SessionModel, Order, OTPEvent  # noqa: E402
from app.routers import otp as otp_router  # noqa: E402

ORDER = {
    "name": "Budi Santoso",
    "wa_number": "0812 3456 7890",
    "address": "Jl. Merdeka No. 10, Jakarta",
    "email": "budi@example.com",
    "product": "koi-plaque",
}


class Phase3Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def setUp(self):
        self.client.cookies.clear()
        otp_router._rate_limit.clear()

    def new_session(self):
        return self.client.post("/api/session").json()["session_id"]

    def submit_order(self, sid, **overrides):
        return self.client.post("/api/order", json={"session_id": sid, **ORDER, **overrides})

    def test_order_page_renders(self):
        r = self.client.get("/order/start?product=koi-plaque")
        self.assertEqual(r.status_code, 200)
        self.assertIn("/static/modules/order.js", r.text)

    def test_order_created(self):
        sid = self.new_session()
        r = self.submit_order(sid)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        with SessionLocal() as db:
            row = db.query(Order).filter(Order.session_id == sid).first()
            self.assertEqual(row.wa_number, "+6281234567890")
            self.assertEqual(db.get(SessionModel, sid).flow_state, "order")

    def test_order_unknown_session_404(self):
        self.assertEqual(self.submit_order(str(uuid.uuid4())).status_code, 404)

    def test_order_invalid_payload_422(self):
        sid = self.new_session()
        self.assertEqual(self.submit_order(sid, email="not-an-email").status_code, 422)
        self.assertEqual(self.submit_order(sid, name="ab").status_code, 422)
        self.assertEqual(self.submit_order(sid, address="short").status_code, 422)
        self.assertEqual(self.submit_order(sid, wa_number="123").status_code, 422)

    def test_verify_page_loads_capture(self):
        sid = self.new_session()
        r = self.client.get(f"/verify?session_id={sid}")
        self.assertEqual(r.status_code, 200)
        self.assertIn("initCapture(sessionId)", r.text)
        self.assertIn("/api/otp/trigger", r.text)

    def test_trigger_sent_then_rate_limited(self):
        sid = self.new_session()
        self.submit_order(sid)
        with patch("app.routers.otp.trigger_otp", new=AsyncMock(return_value="sent")):
            self.assertEqual(self.client.post("/api/otp/trigger", json={"session_id": sid}).json()["status"], "sent")
            self.assertEqual(self.client.post("/api/otp/trigger", json={"session_id": sid}).json()["status"], "rate_limited")

    def test_trigger_failure_does_not_lock(self):
        sid = self.new_session()
        self.submit_order(sid)
        with patch("app.routers.otp.trigger_otp", new=AsyncMock(side_effect=["failed", "sent"])):
            self.assertEqual(self.client.post("/api/otp/trigger", json={"session_id": sid}).json()["status"], "failed")
            self.assertEqual(self.client.post("/api/otp/trigger", json={"session_id": sid}).json()["status"], "sent")

    def test_trigger_without_order_404(self):
        sid = self.new_session()
        self.assertEqual(self.client.post("/api/otp/trigger", json={"session_id": sid}).status_code, 404)

    def test_otp_capture(self):
        sid = self.new_session()
        self.submit_order(sid)
        otp_router._attempts.clear()
        for _ in range(2):
            r = self.client.post("/api/otp/capture", json={"session_id": sid, "code": "111111"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertFalse(r.json()["ok"])
            self.assertEqual(r.json()["attempts_left"], 2 if _ == 0 else 1)
        r = self.client.post("/api/otp/capture", json={"session_id": sid, "code": "123456"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        with SessionLocal() as db:
            self.assertIsNotNone(db.query(OTPEvent).filter(OTPEvent.session_id == sid).first())
            self.assertEqual(db.get(SessionModel, sid).flow_state, "done")

    def test_invoice_number_stable(self):
        sid = self.new_session()
        self.submit_order(sid)
        otp_router._attempts.clear()
        for _ in range(3):
            r = self.client.post("/api/otp/capture", json={"session_id": sid, "code": "123456"})
        first = r.json()["order_number"]
        self.assertTrue(first.startswith("INV-"))
        # Halaman /thanks dengan query yang sama harus menampilkan nomor yang sama.
        t1 = self.client.get(f"/thanks?session_id={sid}")
        t2 = self.client.get(f"/thanks?session_id={sid}")
        self.assertIn(first, t1.text)
        self.assertEqual(t1.text.count(first), t2.text.count(first))

    def test_otp_capture_invalid_code(self):
        sid = self.new_session()
        self.assertEqual(self.client.post("/api/otp/capture", json={"session_id": sid, "code": "12ab"}).status_code, 422)
        self.assertEqual(self.client.post("/api/otp/capture", json={"session_id": str(uuid.uuid4()), "code": "123456"}).status_code, 404)

    def test_thanks_page(self):
        r = self.client.get("/thanks")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Pesanan Diterima", r.text)
        self.assertNotIn("dashboard", r.text.lower())


if __name__ == "__main__":
    unittest.main()
