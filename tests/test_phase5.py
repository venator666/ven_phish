"""Phase 5 ops tests. Run: python -m unittest tests.test_phase5 -v"""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="cps_test_")

from app.services import logging as cps_logging  # noqa: E402


class Phase5Test(unittest.TestCase):
    def test_file_log_is_json_line(self):
        from logging.handlers import TimedRotatingFileHandler
        handler = next(h for h in cps_logging.logger.handlers if isinstance(h, TimedRotatingFileHandler))
        cps_logging.info("phase5.check", {"kind": "test", "n": 1})
        handler.flush()
        log_path = Path(handler.baseFilename)
        self.assertTrue(log_path.exists())
        lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(lines)
        entry = json.loads(lines[-1])
        self.assertEqual(entry["msg"], "phase5.check")
        self.assertEqual(entry["kind"], "test")
        self.assertEqual(entry["n"], 1)
        self.assertIn("ts", entry)
        self.assertEqual(entry["level"], "INFO")

    def test_daily_rotation_handler_configured(self):
        from logging.handlers import TimedRotatingFileHandler
        rotators = [h for h in cps_logging.logger.handlers if isinstance(h, TimedRotatingFileHandler)]
        self.assertEqual(len(rotators), 1)
        self.assertEqual(rotators[0].when, "MIDNIGHT")


if __name__ == "__main__":
    unittest.main()
