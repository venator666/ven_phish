"""Spear campaigns: a target gets a tokenised link and must confirm their WA number.

Token is opaque (secrets.token_urlsafe) and stored in the DB, so it can be
revoked, expires and is single-purpose. The target number never appears in a URL.
"""
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session as DBSession

from app.config import settings
from app.database import SessionLocal
from app.models import SpearCampaign
from app.routers.dashboard import require_auth
from app.routers.session import ensure_session
from app.services.phone import normalize_wa, valid_wa

router = APIRouter()          # admin endpoints (dashboard instance only)
public_router = APIRouter()   # target-facing pages (public instance)

SPEAR_COOKIE = "cpspear"


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _now() -> datetime:
    return datetime.utcnow()


def _public_base() -> str:
    return (settings.PUBLIC_BASE_URL or settings.BASE_URL).rstrip("/")


def public_link(token: str) -> str:
    return f"{_public_base()}/s/{token}"


def _is_active(c: SpearCampaign) -> bool:
    if c.status != "pending":
        return False
    try:
        return datetime.fromisoformat(c.expires_at) > _now()
    except (TypeError, ValueError):
        return False


def _get_campaign(db: DBSession, token: str) -> SpearCampaign:
    c = db.query(SpearCampaign).filter(SpearCampaign.token == token).first()
    if not c:
        raise HTTPException(status_code=404, detail="link not found")
    if c.status == "pending" and not _is_active(c):
        c.status = "expired"
        db.commit()
    if c.status != "pending":
        raise HTTPException(status_code=410, detail="link expired")
    return c


def _ttl_seconds(c: SpearCampaign) -> int:
    """Remaining lifetime of the campaign, clamped to one year (cookie max)."""
    try:
        left = int((datetime.fromisoformat(c.expires_at) - _now()).total_seconds())
    except (TypeError, ValueError):
        left = settings.SPEAR_TTL_HOURS * 3600
    return max(60, min(left, 365 * 24 * 3600))


# --- admin ------------------------------------------------------------------

class SpearCreate(BaseModel):
    wa_number: str
    label: str | None = None
    ttl_hours: int | None = None

    @field_validator("wa_number")
    @classmethod
    def wa_fmt(cls, v):
        v = normalize_wa(v)
        if not valid_wa(v):
            raise ValueError("invalid E.164 format")
        return v


def _row(c: SpearCampaign) -> dict:
    return {
        "id": c.id,
        "token": c.token,
        "link": public_link(c.token),
        "wa_number": c.wa_number,
        "label": c.label,
        "status": c.status,
        "attempts": c.attempts,
        "session_id": c.session_id,
        "created_at": c.created_at,
        "expires_at": c.expires_at,
        "verified_at": c.verified_at,
    }


@router.post("/api/spear")
async def create_spear(payload: SpearCreate, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    ttl = max(1, min(payload.ttl_hours or settings.SPEAR_TTL_HOURS, 24 * 30))
    campaign = SpearCampaign(
        token=secrets.token_urlsafe(16),
        wa_number=payload.wa_number,
        label=payload.label,
        status="pending",
        attempts=0,
        expires_at=(_now() + timedelta(hours=ttl)).isoformat(),
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return _row(campaign)


@router.get("/api/spear")
async def list_spear(db: DBSession = Depends(get_db), _=Depends(require_auth)):
    rows = db.query(SpearCampaign).order_by(SpearCampaign.id.desc()).all()
    for c in rows:
        if c.status == "pending" and not _is_active(c):
            c.status = "expired"
    db.commit()
    return [_row(c) for c in rows]


@router.delete("/api/spear/{campaign_id}")
async def revoke_spear(campaign_id: int, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    c = db.get(SpearCampaign, campaign_id)
    if not c:
        raise HTTPException(status_code=404, detail="campaign not found")
    c.status = "expired"
    db.commit()
    return {"ok": True, "revoked": campaign_id}




# --- public (target-facing) -------------------------------------------------

@public_router.get("/s/{token}")
async def spear_page(request: Request, token: str, db: DBSession = Depends(get_db)):
    """Mark the browser with the campaign, then send the target through the
    normal clone → order → OTP flow. The number is matched at order submit."""
    c = _get_campaign(db, token)
    jar = Response()
    session_id = ensure_session(db, request, jar, request.cookies.get("cpsid"))

    redirect = RedirectResponse(url="/", status_code=303)
    for header, value in jar.headers.items():
        if header.lower() == "set-cookie":
            redirect.headers.append(header, value)
    redirect.set_cookie(
        key=SPEAR_COOKIE,
        value=c.token,
        max_age=_ttl_seconds(c),
        path="/",
        httponly=True,
        samesite="lax",
    )
    return redirect

