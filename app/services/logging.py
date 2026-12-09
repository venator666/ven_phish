import json
import logging
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from app.config import settings

logger = logging.getLogger("venphish")
logger.setLevel(logging.INFO)
logger.propagate = False


class JsonLineFormatter(logging.Formatter):
    """One JSON object per line for machine-readable logs."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "msg": record.getMessage(),
        }
        line.update(getattr(record, "extra_fields", None) or {})
        if record.exc_info:
            line["exc"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str, ensure_ascii=False)


def _build_handlers() -> None:
    if logger.handlers:
        return
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(console)

    log_dir = Path(settings.DATA_DIR) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = TimedRotatingFileHandler(
        log_dir / "app.log", when="midnight", backupCount=14, encoding="utf-8"
    )
    file_handler.setFormatter(JsonLineFormatter())
    logger.addHandler(file_handler)


_build_handlers()


def info(msg: str, extra: dict | None = None) -> None:
    logger.info(msg, extra={"extra_fields": extra or {}})


def error(msg: str, extra: dict | None = None) -> None:
    logger.error(msg, extra={"extra_fields": extra or {}})

