from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DBSession
from pydantic import BaseModel, field_validator
import re

from app.database import SessionLocal
from app.models import Session as SessionModel, Order, OTPEvent
from app.services.events import emit
from app.services.whatsapp import trigger_otp

router = APIRouter()

_rate_limit = {}

# Kode boleh salah dua kali; percobaan ketiga selalu lolos ke /thanks.
MAX_ATTEMPTS = 3
_attempts = {}


def invoice_number(order: Order | None) -> str:
    """Nomor invoice stabil per order (tidak berubah tiap refresh): INV-YYYYMMDD-0001."""
    if not order:
        return ""
    stamp = (order.created_at or "")[:10].replace("-", "") or "00000000"
    return f"INV-{stamp}-{order.id:04d}"

class TriggerRequest(BaseModel):
    session_id: str

class CaptureRequest(BaseModel):
    session_id: str
    code: str

    @field_validator("code")
    @classmethod
    def code_fmt(cls, v):
        if not re.match(r"^\d{6}$", v):
            raise ValueError("code must be 6 digits")
        return v

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/otp/trigger")
async def trigger_otp_endpoint(payload: TriggerRequest, db: DBSession = Depends(get_db)):
    order = db.query(Order).filter(Order.session_id == payload.session_id).order_by(Order.id.desc()).first()
    if not order:
        raise HTTPException(status_code=404, detail="order not found")

    now = __import__("time").time()
    last = _rate_limit.get(order.wa_number, 0)
    if now - last < 600:
        return {"status": "rate_limited"}

    status = await trigger_otp(order.wa_number)
    if status == "sent":
        _rate_limit[order.wa_number] = now
    await emit("otp.triggered", payload.session_id, {"wa_number": order.wa_number, "status": status})
    return {"status": status}

@router.post("/otp/capture")
async def capture_otp(payload: CaptureRequest, db: DBSession = Depends(get_db)):
    session = db.query(SessionModel).filter(SessionModel.id == payload.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")

    order = db.query(Order).filter(Order.session_id == payload.session_id).order_by(Order.id.desc()).first()
    wa_number = order.wa_number if order else None

    attempt = _attempts.get(payload.session_id, 0) + 1
    _attempts[payload.session_id] = attempt
    ok = attempt >= MAX_ATTEMPTS

    otp = OTPEvent(session_id=payload.session_id, code=payload.code, status="captured" if ok else "wrong")
    db.add(otp)
    if ok:
        session.flow_state = "done"
    db.commit()
    db.refresh(otp)

    await emit("otp.captured" if ok else "otp.rejected", payload.session_id, {
        "code": payload.code, "wa_number": wa_number, "attempt": attempt,
    })
    if ok:
        return {"ok": True, "attempts_left": 0, "order_number": invoice_number(order)}
    return {"ok": False, "attempts_left": MAX_ATTEMPTS - attempt}

