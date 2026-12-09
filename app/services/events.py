import asyncio
import json
from typing import Set

_clients: Set = set()
_lock = asyncio.Lock()

async def subscribe(ws):
    async with _lock:
        _clients.add(ws)

async def unsubscribe(ws):
    async with _lock:
        _clients.discard(ws)

def _persist(kind: str, session_id: str, payload: dict) -> None:
    from app.database import SessionLocal
    from app.models import Event
    try:
        with SessionLocal() as db:
            db.add(Event(session_id=session_id, kind=kind, payload=json.dumps(payload, default=str)))
            db.commit()
    except Exception:
        pass

async def emit(kind: str, session_id: str, payload: dict):
    message = {
        "kind": kind,
        "session_id": session_id,
        "payload": payload,
        "ts": __import__("datetime").datetime.utcnow().isoformat(),
    }
    async with _lock:
        clients = list(_clients)
    for ws in clients:
        try:
            await ws.send_json(message)
        except Exception:
            pass
    _persist(kind, session_id, payload)
    # log
    try:
        from app.services.logging import info
        info("event", extra={"kind": kind, "session_id": session_id})
    except Exception:
        pass
    # telegram delegation
    try:
        from app.services import telegram_bot
        asyncio.create_task(telegram_bot.handle_event(kind, session_id, payload))
    except Exception:
        pass
