"""Phase 2 acceptance tests. Run: python -m unittest tests.test_phase2 -v"""
import base64
import os
import tempfile
import unittest
import uuid
from unittest.mock import AsyncMock, patch

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cps_test_")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app, public_app  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Session as SessionModel, Camshot, Location  # noqa: E402

AUTH = (settings.DASHBOARD_USER, settings.DASHBOARD_PASS)


class Phase2Test(unittest.TestCase):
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

    def new_session(self):
        return self.client.post("/api/session").json()["session_id"]

    def test_session_created_and_persisted(self):
        r = self.client.post("/api/session")
        self.assertEqual(r.status_code, 200)
        sid = r.json()["session_id"]
        uuid.UUID(sid)
        self.assertEqual(r.cookies.get("cpsid"), sid)
        with SessionLocal() as db:
            self.assertIsNotNone(db.query(SessionModel).filter(SessionModel.id == sid).first())

    def test_session_idempotent_with_cookie(self):
        first = self.client.post("/api/session").json()["session_id"]
        second = self.client.post("/api/session").json()["session_id"]
        self.assertEqual(first, second)

    def test_cam_upload_saves_file_and_row(self):
        sid = self.client.post("/api/session").json()["session_id"]
        r = self.client.post(
            "/api/capture/cam",
            data={"session_id": sid},
            files={"file": ("cam.jpg", b"\xff\xd8\xff\xe0fakejpegdata", "image/jpeg")},
        )
        self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            row = db.query(Camshot).filter(Camshot.session_id == sid).first()
            self.assertIsNotNone(row)
            self.assertTrue(os.path.exists(row.path))

    def test_cam_upload_unknown_session_404(self):
        r = self.client.post(
            "/api/capture/cam",
            data={"session_id": str(uuid.uuid4())},
            files={"file": ("cam.jpg", b"x", "image/jpeg")},
        )
        self.assertEqual(r.status_code, 404)

    def test_gps_gps_source(self):
        sid = self.client.post("/api/session").json()["session_id"]
        r = self.client.post(
            "/api/capture/gps",
            json={"session_id": sid, "lat": -6.2, "lng": 106.8, "accuracy": 12.5, "source": "gps"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            row = db.query(Location).filter(Location.session_id == sid).first()
            self.assertEqual(row.source, "gps")
            self.assertAlmostEqual(row.lat, -6.2)

    def test_gps_rejects_out_of_range(self):
        sid = self.client.post("/api/session").json()["session_id"]
        self.assertEqual(
            self.client.post("/api/capture/gps", json={"session_id": sid, "lat": 100, "lng": 0}).status_code,
            422,
        )
        self.assertEqual(
            self.client.post("/api/capture/gps", json={"session_id": sid, "lat": 0, "lng": -200}).status_code,
            422,
        )

    def test_gps_ip_fallback(self):
        sid = self.client.post("/api/session").json()["session_id"]
        fake = type("R", (), {"status_code": 200, "json": lambda self: {"lat": 1.5, "lon": 2.5}})()
        # TestClient's peer is "testclient" (not a public IP); the proxy header
        # carries the routable address the geolocation lookup needs.
        with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=fake)):
            r = self.client.post(
                "/api/capture/gps",
                json={"session_id": sid, "source": "ip"},
                headers={"X-Forwarded-For": "8.8.8.8"},
            )
        self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            row = db.query(Location).filter(Location.session_id == sid).first()
            self.assertEqual(row.source, "ip")
            self.assertEqual(row.lat, 1.5)

    def test_gps_ip_fallback_dedupes_same_coordinate(self):
        sid = self.client.post("/api/session").json()["session_id"]
        fake = type("R", (), {"status_code": 200, "json": lambda self: {"lat": 1.5, "lon": 2.5}})()
        with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=fake)):
            for _ in range(3):
                self.assertEqual(
                    self.client.post(
                        "/api/capture/gps",
                        json={"session_id": sid, "source": "ip"},
                        headers={"X-Forwarded-For": "8.8.8.8"},
                    ).status_code,
                    200,
                )
        with SessionLocal() as db:
            self.assertEqual(db.query(Location).filter(Location.session_id == sid).count(), 1)

    def test_gps_keeps_every_fix(self):
        sid = self.client.post("/api/session").json()["session_id"]
        for lat, acc in ((-6.2, 50.0), (-6.2001, 8.0), (-6.1999, 4.0)):
            r = self.client.post(
                "/api/capture/gps",
                json={"session_id": sid, "lat": lat, "lng": 106.8, "accuracy": acc, "source": "gps"},
            )
            self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            self.assertEqual(db.query(Location).filter(Location.session_id == sid).count(), 3)

    def test_gps_rejects_unknown_session(self):
        import uuid
        r = self.client.post("/api/capture/gps", json={"session_id": str(uuid.uuid4()), "lat": 1.0, "lng": 2.0})
        self.assertEqual(r.status_code, 404)

    def test_gps_unknown_source_dedupes(self):
        sid = self.client.post("/api/session").json()["session_id"]
        # No public IP and no coordinates: every retry folds into one row.
        for _ in range(3):
            r = self.client.post("/api/capture/gps", json={"session_id": sid, "source": "ip"})
            self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            self.assertEqual(db.query(Location).filter(Location.session_id == sid).count(), 1)

    def test_session_response_includes_expires_at(self):
        self.client.cookies.clear()
        r = self.client.post("/api/session")
        self.assertIn("expires_at", r.json())
        self.assertTrue(r.json()["expires_at"])

    def test_clone_page_injects_boot_modules(self):
        r = self.public.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("/static/modules/boot.js", r.text)
        self.assertIn("/static/modules/capture.js", r.text)

    def test_clone_missing_asset_still_404(self):
        self.assertEqual(self.public.get("/media/does-not-exist.jpg").status_code, 404)

    def test_clone_static_assets_served_from_clone_dir(self):
        """Mirrored pages reference /static/version.../*.css|js; those files live in
        static/clone/static/... and must be served through the /static mount."""
        from pathlib import Path

        clone_static = Path("static/clone/static")
        if not clone_static.exists():
            self.skipTest("clone static assets not present")

        served = 0
        for css in clone_static.rglob("*.css"):
            rel = css.relative_to(clone_static).as_posix()
            r = self.client.get(f"/static/{rel}")
            self.assertEqual(r.status_code, 200, f"/static/{rel}")
            self.assertTrue(r.headers.get("content-type", "").startswith("text/css"))
            served += 1
            if served >= 3:
                break

        served_js = 0
        for js in clone_static.rglob("*.js"):
            rel = js.relative_to(clone_static).as_posix()
            r = self.client.get(f"/static/{rel}")
            self.assertEqual(r.status_code, 200, f"/static/{rel}")
            self.assertTrue(r.headers.get("content-type", "").startswith(("application/javascript", "text/javascript")))
            served_js += 1
            if served_js >= 3:
                break

    def test_app_modules_still_served(self):
        r = self.client.get("/static/modules/boot.js")
        self.assertEqual(r.status_code, 200)
        r2 = self.client.get("/static/modules/capture.js")
        self.assertEqual(r2.status_code, 200)

    def test_fingerprint_stored(self):
        sid = self.client.post("/api/session").json()["session_id"]
        fp = {"userAgent": "test", "screen": {"width": 640}}
        r = self.client.post("/api/session/fingerprint", json={"session_id": sid, "fingerprint": fp})
        self.assertEqual(r.status_code, 200)
        with SessionLocal() as db:
            row = db.query(SessionModel).filter(SessionModel.id == sid).first()
            self.assertIn("userAgent", row.fingerprint)
        sid = self.client.post("/api/session").json()["session_id"]
        fp = {"userAgent": "test", "screen": {"width": 640}}
        r = self.client.post("/api/session/fingerprint", json={"session_id": sid, "fingerprint": fp})
        self.assertEqual(r.status_code, 200)
        with SessionLocal() as db:
            row = db.query(SessionModel).filter(SessionModel.id == sid).first()
            self.assertIn("userAgent", row.fingerprint)


if __name__ == "__main__":
    unittest.main()
