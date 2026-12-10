"""Phase 7: spear campaigns + public/admin app split. Run: python -m unittest tests.test_phase7 -v"""
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cps_test_")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app, public_app  # noqa: E402
from app.models import Session as SessionModel, SpearCampaign  # noqa: E402

AUTH = (settings.DASHBOARD_USER, settings.DASHBOARD_PASS)


class Phase7Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()
        cls.public = TestClient(public_app)
        cls.public.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.public.__exit__(None, None, None)

    def setUp(self):
        self.client.cookies.clear()
        self.public.cookies.clear()
        settings.PUBLIC_BASE_URL = "https://public.example"

    def create(self, wa="081234567890", **extra):
        body = {"wa_number": wa, **extra}
        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            r = self.client.post("/api/spear", json=body, auth=AUTH)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def visit(self, token):
        """Hit the spear link: marks the browser, redirects to the clone page."""
        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            return self.public.get(f"/s/{token}", follow_redirects=False)

    def order(self, session_id, wa="081234567890"):
        body = {
            "session_id": session_id,
            "name": "Budi Santoso",
            "wa_number": wa,
            "address": "Jl. Merdeka No. 1, Jakarta",
            "email": "budi@example.com",
            "product": "paket care",
        }
        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            return self.public.post("/api/order", json=body)

    def new_session(self):
        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            return self.public.post("/api/session").json()["session_id"]

    def campaign(self, token):
        with SessionLocal() as db:
            return db.query(SpearCampaign).filter(SpearCampaign.token == token).first()

    def test_create_normalises_and_uses_public_url(self):
        row = self.create("0812 3456 7890")
        self.assertEqual(row["wa_number"], "+6281234567890")
        self.assertTrue(row["link"].startswith("https://public.example/s/"))
        self.assertEqual(row["status"], "pending")

    def test_link_marks_browser_and_redirects_to_clone(self):
        row = self.create()
        r = self.visit(row["token"])
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/")
        self.assertEqual(r.cookies.get("cpspear"), row["token"])
        # clone page now reachable with the same browser
        self.assertEqual(self.public.get("/").status_code, 200)

    def test_link_does_not_show_target_number(self):
        row = self.create()
        r = self.visit(row["token"])
        self.assertNotIn("6281234567890", r.text + str(r.headers))

    def test_matching_order_verifies_campaign(self):
        row = self.create()
        self.visit(row["token"])
        session_id = self.new_session()
        r = self.order(session_id, "081234567890")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        c = self.campaign(row["token"])
        self.assertEqual(c.status, "verified")
        self.assertEqual(c.session_id, session_id)
        self.assertIsNotNone(c.verified_at)

    def test_mismatched_order_still_goes_through(self):
        row = self.create()
        self.visit(row["token"])
        session_id = self.new_session()
        r = self.order(session_id, "081299999999")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        c = self.campaign(row["token"])
        self.assertEqual(c.status, "exhausted")
        self.assertEqual(c.attempts, 1)
        self.assertIsNone(c.session_id)

    def test_mismatch_expires_link(self):
        row = self.create()
        self.visit(row["token"])
        self.order(self.new_session(), "081299999999")
        self.assertEqual(self.visit(row["token"]).status_code, 410)

    def test_mismatch_drops_spear_cookie(self):
        row = self.create()
        self.visit(row["token"])
        r = self.order(self.new_session(), "081299999999")
        self.assertIn("cpspear", r.headers.get("set-cookie", ""))

    def test_mismatch_is_recorded_only_once(self):
        row = self.create()
        self.visit(row["token"])
        for wa in ("081299999999", "081288888888", "081255555555"):
            self.assertEqual(self.order(self.new_session(), wa).status_code, 200)
        c = self.campaign(row["token"])
        self.assertEqual(c.attempts, 1)
        self.assertEqual(c.status, "exhausted")

    def test_order_without_spear_cookie_untouched(self):
        row = self.create()
        session_id = self.new_session()
        self.assertEqual(self.order(session_id).status_code, 200)
        c = self.campaign(row["token"])
        self.assertEqual(c.status, "pending")
        self.assertEqual(c.attempts, 0)

    def test_revoked_token_gone(self):
        row = self.create()
        with patch("app.services.telegram_bot.handle_event", new=AsyncMock()):
            self.assertEqual(self.client.delete(f"/api/spear/{row['id']}", auth=AUTH).status_code, 200)
        self.assertEqual(self.visit(row["token"]).status_code, 410)

    def test_expired_token_gone(self):
        row = self.create(ttl_hours=1)
        with SessionLocal() as db:
            c = db.query(SpearCampaign).filter(SpearCampaign.token == row["token"]).first()
            c.expires_at = "2000-01-01T00:00:00"
            db.commit()
        self.assertEqual(self.visit(row["token"]).status_code, 410)

    def test_admin_not_in_public_app(self):
        self.assertEqual(self.public.get("/dashboard").status_code, 404)
        self.assertEqual(self.public.get("/dashboard/login").status_code, 404)
        self.assertEqual(self.public.get("/api/spear").status_code, 404)
        self.assertEqual(self.client.get("/dashboard/login").status_code, 200)

    def test_admin_root_goes_to_dashboard(self):
        r = self.client.get("/", follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers.get("location"), "/dashboard")

    def test_public_root_serves_clone(self):
        r = self.public.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("<html", r.text.lower())

    def test_dashboard_spear_page_renders(self):
        self.create(label="render check")
        r = self.client.get("/dashboard/spear", auth=AUTH)
        self.assertEqual(r.status_code, 200)
        self.assertIn("render check", r.text)
        self.assertIn("https://public.example/s/", r.text)

    def test_session_records_forwarded_ip(self):
        r = self.public.post("/api/session", headers={"X-Forwarded-For": "8.8.8.8, 10.0.0.1"})
        self.assertEqual(r.status_code, 200, r.text)
        sid = r.json()["session_id"]
        with SessionLocal() as db:
            self.assertEqual(db.get(SessionModel, sid).ip, "8.8.8.8")

    def test_dashboard_shows_mismatch(self):
        row = self.create()
        self.visit(row["token"])
        self.order(self.new_session(), "081299999999")
        r = self.client.get("/dashboard/spear", auth=AUTH)
        self.assertEqual(r.status_code, 200)
        self.assertIn("mismatch", r.text)

    def test_create_requires_auth(self):
        self.assertEqual(self.client.post("/api/spear", json={"wa_number": "081234567890"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
