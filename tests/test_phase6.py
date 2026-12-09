"""Telegram two-way bot tests. Run: python -m unittest tests.test_phase6 -v"""
import asyncio
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cps_test_")

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Camshot, Location, OTPEvent, Order, Session as SessionModel  # noqa: E402
from app.services import telegram_bot  # noqa: E402

CHAT = str(settings.TELEGRAM_CHAT_ID)


class Phase6Test(unittest.TestCase):
    def setUp(self):
        settings.TELEGRAM_BOT_TOKEN = "test-token"
        settings.TELEGRAM_CHAT_ID = "4242"
        self.prefix = os.urandom(4).hex()
        self.sid = f"{self.prefix}-1111-2222-3333-{os.urandom(4).hex()}"
        with SessionLocal() as db:
            db.add(SessionModel(id=self.sid, ip="8.8.8.8", flow_state="order"))
            db.add(Order(session_id=self.sid, name="Budi", wa_number="+6281234567890",
                         address="Jl. Merdeka 10", email="b@example.com", product="care"))
            db.add(Order(session_id=self.sid, name="Budi", wa_number="+6281234567890",
                         address="Jl. Merdeka 10", email="b@example.com", product="care"))
            db.add(OTPEvent(session_id=self.sid, code="123456"))
            db.add(Location(session_id=self.sid, lat=-6.2, lng=106.8, source="gps", accuracy=12))
            db.add(Camshot(session_id=self.sid, path=os.path.join(tempfile.gettempdir(), "nope.jpg"), width=10, height=10))
            db.commit()

    def update(self, text, chat_id="4242"):
        return {"update_id": 1, "message": {"chat": {"id": int(chat_id)}, "text": text}}

    def run_update(self, text, chat_id="4242"):
        with patch.object(telegram_bot, "send_reply", new=AsyncMock()) as reply, \
             patch.object(telegram_bot, "send_location", new=AsyncMock()) as loc, \
             patch.object(telegram_bot, "send_photo", new=AsyncMock(return_value=None)) as photo:
            asyncio.run(telegram_bot.handle_update(self.update(text, chat_id)))
        return reply, loc, photo

    def test_help_lists_commands(self):
        reply, _, _ = self.run_update("/help")
        text = reply.await_args.args[0]
        for cmd in ("/sessions", "/session", "/cam", "/loc", "/orders", "/otp", "/help"):
            self.assertIn(cmd, text)

    def test_help_with_bot_suffix(self):
        reply, _, _ = self.run_update("/help@CamPhishBot")
        self.assertIn("/loc", reply.await_args.args[0])

    def test_unknown_chat_ignored(self):
        reply, _, _ = self.run_update("/help", chat_id="999")
        reply.assert_not_called()

    def test_sessions_lists_new_session(self):
        reply, _, _ = self.run_update("/sessions")
        self.assertIn(self.sid[:8], reply.await_args.args[0])

    def test_session_prefix_resolves(self):
        reply, _, _ = self.run_update(f"/session {self.prefix}")
        self.assertIn(self.sid, reply.await_args.args[0])

    def test_session_missing_prefix(self):
        reply, _, _ = self.run_update("/session zzzzzzzz")
        self.assertIn("tidak ditemukan", reply.await_args.args[0])

    def test_ambiguous_prefix_lists_candidates(self):
        with SessionLocal() as db:
            db.add(SessionModel(id=f"{self.prefix}-9999-0000-1111-{os.urandom(4).hex()}"))
            db.commit()
        reply, _, _ = self.run_update(f"/session {self.prefix}")
        self.assertIn("Prefix ambigu", reply.await_args.args[0])

    def test_orders_dedupes_per_wa(self):
        reply, _, _ = self.run_update(f"/orders {self.prefix}")
        self.assertEqual(reply.await_args.args[0].count("+6281234567890"), 1)

    def test_otp_shows_code(self):
        reply, _, _ = self.run_update(f"/otp {self.prefix}")
        self.assertIn("123456", reply.await_args.args[0])

    def test_loc_sends_pin(self):
        reply, loc, _ = self.run_update(f"/loc {self.prefix}")
        self.assertIn("-6.2", reply.await_args.args[0])
        loc.assert_awaited_once()
        self.assertEqual(loc.await_args.args[1:3], (-6.2, 106.8))

    def test_cam_falls_back_when_file_missing(self):
        reply, _, photo = self.run_update(f"/cam {self.prefix}")
        photo.assert_awaited_once()
        self.assertIn("tidak bisa dikirim", reply.await_args.args[0])

    def test_empty_ref_uses_newest_session(self):
        reply, _, _ = self.run_update("/session")
        self.assertIn(self.sid, reply.await_args.args[0])

    def test_poll_offset_advances_and_stops(self):
        stop = asyncio.Event()

        async def fake_update(update):
            stop.set()

        responses = [
            type("R", (), {"status_code": 200, "json": lambda self: {"result": [{"update_id": 41, "message": {}}]}})(),
        ]
        with patch.object(telegram_bot, "_api", new=AsyncMock()), \
             patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=responses)) as get, \
             patch.object(telegram_bot, "handle_update", new=fake_update):
            asyncio.run(asyncio.wait_for(telegram_bot.poll_updates(stop), timeout=5))

        self.assertEqual(get.call_args.kwargs["params"]["offset"], 0)
        self.assertTrue(stop.is_set())
