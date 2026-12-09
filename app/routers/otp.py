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

    otp = OTPEvent(session_id=payload.session_id, code=payload.code, status="captured")
    db.add(otp)
    session.flow_state = "done"
    db.commit()
    db.refresh(otp)

    await emit("otp.captured", payload.session_id, {"code": payload.code, "wa_number": wa_number})
    return {"ok": True}
