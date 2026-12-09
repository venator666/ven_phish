from fastapi import APIRouter, Depends, Request, Response, Cookie
from sqlalchemy.orm import Session as DBSession
from pydantic import BaseModel
import uuid
from datetime import datetime, timedelta

from app.database import SessionLocal
from app.models import Session as SessionModel
from app.services.events import emit

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class SessionCreateResponse(BaseModel):
    ok: bool
    session_id: str
    expires_at: str | None = None

@router.post("/session", response_model=SessionCreateResponse)
async def create_session(
    request: Request,
    response: Response,
    cpsid: str = Cookie(default=None),
    db: DBSession = Depends(get_db),
):
    if cpsid:
        existing = db.query(SessionModel).filter(SessionModel.id == cpsid).first()
        if existing:
            return {"ok": True, "session_id": cpsid, "expires_at": None}

    session_id = str(uuid.uuid4())
    session = SessionModel(
        id=session_id,
        ip=request.client.host if request.client else "unknown",
        user_agent=request.headers.get("user-agent", ""),
    )
    db.add(session)
    db.commit()

    response.set_cookie(key="cpsid", value=session_id, httponly=False, samesite="lax", max_age=31536000)
    await emit("session.created", session_id, {"ip": session.ip, "user_agent": session.user_agent})
    expires_at = (datetime.utcnow() + timedelta(days=365)).isoformat()
    return {"ok": True, "session_id": session_id, "expires_at": expires_at}
