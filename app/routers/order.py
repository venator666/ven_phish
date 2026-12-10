import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session as DBSession
from pydantic import BaseModel, EmailStr, field_validator
from datetime import datetime

from app.database import SessionLocal
from app.models import Session as SessionModel, Order, SpearCampaign
from app.services.events import emit
from app.services.phone import normalize_wa, valid_wa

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
        v = normalize_wa(v)
        if not valid_wa(v):
            raise ValueError("invalid E.164 format")
        return v

class OrderResponse(BaseModel):
    ok: bool
    order_id: int

@router.post("/order", response_model=OrderResponse)
async def create_order(payload: OrderCreate, request: Request, response: Response, db: DBSession = Depends(get_db)):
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

    await _match_spear(request, db, payload.session_id, payload.wa_number, response)
    return {"ok": True, "order_id": order.id}


async def _match_spear(request: Request, db: DBSession, session_id: str, wa_number: str, response: Response | None = None) -> None:
    """A spear visit sets a cookie; compare the ordered number with the target one.

    The number is matched once: a mismatch is recorded (attempts = 1), the
    campaign is exhausted and never blocks the order.
    """
    from app.routers.spear import SPEAR_COOKIE

    token = request.cookies.get(SPEAR_COOKIE)
    if not token:
        return
    c = db.query(SpearCampaign).filter(SpearCampaign.token == token, SpearCampaign.status == "pending").first()
    if not c:
        return

    if hmac.compare_digest(normalize_wa(wa_number), c.wa_number or ""):
        c.status = "verified"
        c.session_id = session_id
        c.verified_at = datetime.utcnow().isoformat()
        db.commit()
        await emit("spear.verified", session_id, {
            "campaign_id": c.id, "label": c.label, "wa_number": c.wa_number,
        })
        return

    if c.attempts:
        return
    c.attempts = 1
    c.status = "exhausted"
    db.commit()
    await emit("spear.failed", session_id, {
        "campaign_id": c.id, "label": c.label, "given": wa_number, "attempts": 1,
    })
    if response is not None:
        # The marker is dead; drop it so a second order is not matched again.
        response.delete_cookie(SPEAR_COOKIE, path="/")

