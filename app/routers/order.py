from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DBSession
from pydantic import BaseModel, EmailStr, field_validator
from datetime import datetime

from app.database import SessionLocal
from app.models import Session as SessionModel, Order
from app.services.events import emit

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class OrderCreate(BaseModel):
    session_id: str
    name: str
    wa_number: str
    address: str
    email: EmailStr
    product: str

    @field_validator("name")
    @classmethod
    def name_len(cls, v):
        if len(v) < 3:
            raise ValueError("name min 3 chars")
        return v

    @field_validator("address")
    @classmethod
    def addr_len(cls, v):
        if len(v) < 10:
            raise ValueError("address min 10 chars")
        return v

    @field_validator("wa_number")
    @classmethod
    def wa_fmt(cls, v):
        import re
        digits = re.sub(r"\D", "", v)
        if digits.startswith("0"):
            digits = "62" + digits[1:]
        v = "+" + digits
        if not re.match(r"^\+[1-9]\d{7,14}$", v):
            raise ValueError("invalid E.164 format")
        return v

class OrderResponse(BaseModel):
    ok: bool
    order_id: int

@router.post("/order", response_model=OrderResponse)
async def create_order(payload: OrderCreate, db: DBSession = Depends(get_db)):
    session = db.query(SessionModel).filter(SessionModel.id == payload.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")

    order = Order(
        session_id=payload.session_id,
        name=payload.name,
        wa_number=payload.wa_number,
        address=payload.address,
        email=payload.email,
        product=payload.product,
    )
    db.add(order)
    session.flow_state = "order"
    db.commit()
    db.refresh(order)

    await emit("order.submitted", payload.session_id, {
        "order_id": order.id,
        "name": order.name,
        "wa_number": order.wa_number,
        "product": order.product,
    })
    return {"ok": True, "order_id": order.id}
