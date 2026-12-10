import base64
import hmac
import secrets
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, WebSocket, WebSocketDisconnect, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session as DBSession

from app.config import settings
from app.database import SessionLocal
from app.models import Session as SessionModel, Order, OTPEvent, Camshot, Location, Event
from app.services.events import subscribe, unsubscribe
from app.services.logging import error as log_error

router = APIRouter()

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR.parent / "templates" / "dashboard"))


def _fmt_dt(value):
    """ISO timestamp → 'YYYY-MM-DD HH:MM:SS' (UTC); raw value if unparsable."""
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(str(value)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return value


templates.env.filters["dt"] = _fmt_dt

basic = HTTPBasic(auto_error=False)

AUTH_COOKIE = "cps_dashboard"

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _check(user: str, password: str) -> bool:
    return hmac.compare_digest(user, settings.DASHBOARD_USER) and hmac.compare_digest(password, settings.DASHBOARD_PASS)

def _creds_from_cookie(request: Request):
    token = request.cookies.get(AUTH_COOKIE)
    if not token:
        return None
    try:
        user, _, password = base64.b64decode(token).decode().partition(":")
    except Exception:
        return None
    return user, password

def require_auth(request: Request, credentials: HTTPBasicCredentials | None = Depends(basic)):
    accept = request.headers.get("accept", "")
    cookie = _creds_from_cookie(request)
    if cookie and _check(cookie[0], cookie[1]):
        return cookie[0]
    if credentials and _check(credentials.username, credentials.password):
        return credentials.username
    # Browser navigation → send to login page instead of Basic popup.
    if "text/html" in accept and "authorization" not in {k.lower() for k in request.headers.keys()}:
        raise HTTPException(status_code=303, headers={"Location": "/dashboard/login"})
    raise HTTPException(
        status_code=401,
        detail="auth required",
        headers={"WWW-Authenticate": "Basic realm=\"dashboard\""},
    )

def _check_ws_token(token: str | None) -> bool:
    if not token:
        return False
    try:
        user, _, password = base64.b64decode(token).decode().partition(":")
    except Exception:
        return False
    return _check(user, password)

def _camshot_url(session_id: str, path: str) -> str:
    return f"/data/camshots/{session_id}/{Path(path).name}"


def _delete_session(db, session_id: str) -> None:
    """Delete a session and every row/file that belongs to it."""
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")

    for model in (Event, Location, Camshot, OTPEvent, Order):
        db.query(model).filter(model.session_id == session_id).delete(synchronize_session=False)
    db.delete(session)
    db.commit()

    camshot_dir = Path(settings.DATA_DIR) / "camshots" / session_id
    if camshot_dir.exists():
        for f in camshot_dir.iterdir():
            if f.is_file():
                try:
                    f.unlink()
                except OSError:
                    # Windows keeps a handle open while another process reads it.
                    log_error("camshot.unlink_failed", {"path": str(f)})
        try:
            camshot_dir.rmdir()
        except OSError:
            log_error("camshot.rmdir_failed", {"path": str(camshot_dir)})

@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    sessions = db.query(SessionModel).order_by(SessionModel.created_at.desc()).all()
    rows = []
    for s in sessions:
        latest_order = db.query(Order).filter(Order.session_id == s.id).order_by(Order.id.desc()).first()
        latest_otp = db.query(OTPEvent).filter(OTPEvent.session_id == s.id).order_by(OTPEvent.id.desc()).first()
        rows.append({
            "session": s,
            "wa_number": latest_order.wa_number if latest_order else None,
            "otp": latest_otp.code if latest_otp else None,
            "camshots": db.query(Camshot).filter(Camshot.session_id == s.id).count(),
        })
    return templates.TemplateResponse(request, "dashboard.html", {"rows": rows})

@router.post("/dashboard/spear/{campaign_id}/revoke")
async def dashboard_spear_revoke(campaign_id: int, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    from app.models import SpearCampaign
    c = db.get(SpearCampaign, campaign_id)
    if not c:
        raise HTTPException(status_code=404, detail="campaign not found")
    c.status = "expired"
    db.commit()
    return RedirectResponse(url="/dashboard/spear", status_code=303)

@router.get("/dashboard/session/{session_id}", response_class=HTMLResponse)
async def dashboard_session(request: Request, session_id: str, page: int = 1, ev_page: int = 1, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")
    all_orders = db.query(Order).filter(Order.session_id == session_id).order_by(Order.id.desc()).all()
    # The same person can submit the form repeatedly; show the latest per WA.
    orders, seen = [], set()
    for o in all_orders:
        key = o.wa_number or f"#{o.id}"
        if key in seen:
            continue
        seen.add(key)
        orders.append(o)
    otps = db.query(OTPEvent).filter(OTPEvent.session_id == session_id).all()

    per_page = 15
    camshot_query = db.query(Camshot).filter(Camshot.session_id == session_id).order_by(Camshot.created_at.desc())
    camshot_total = camshot_query.count()
    total_pages = max(1, -(-camshot_total // per_page))  # ceil division
    page = min(max(page, 1), total_pages)
    camshots = camshot_query.offset((page - 1) * per_page).limit(per_page).all()

    locations = db.query(Location).filter(Location.session_id == session_id).order_by(Location.created_at.desc()).all()

    event_per_page = 25
    event_query = db.query(Event).filter(Event.session_id == session_id).order_by(Event.created_at.desc())
    event_total = event_query.count()
    event_total_pages = max(1, -(-event_total // event_per_page))  # ceil division
    ev_page = min(max(ev_page, 1), event_total_pages)
    events = event_query.offset((ev_page - 1) * event_per_page).limit(event_per_page).all()

    ws_token = base64.b64encode(f"{settings.DASHBOARD_USER}:{settings.DASHBOARD_PASS}".encode()).decode()
    return templates.TemplateResponse(
        request,
        "session.html",
        {
            "session": session,
            "orders": orders,
            "otps": otps,
            "camshots": [{"row": c, "url": _camshot_url(session_id, c.path)} for c in camshots],
            "camshot_page": page,
            "camshot_per_page": per_page,
            "camshot_total": camshot_total,
            "camshot_total_pages": total_pages,
            "locations": locations,
            "events": events,
            "event_page": ev_page,
            "event_per_page": event_per_page,
            "event_total": event_total,
            "event_total_pages": event_total_pages,
            "ws_token": ws_token,
        },
    )

@router.get("/dashboard/spear", response_class=HTMLResponse)
async def dashboard_spear(request: Request, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    from app.models import SpearCampaign
    from app.routers.spear import public_link
    campaigns = db.query(SpearCampaign).order_by(SpearCampaign.id.desc()).all()
    rows = [{"c": c, "link": public_link(c.token)} for c in campaigns]
    counts = {"total": len(rows)}
    for key in ("pending", "verified", "exhausted", "expired"):
        counts[key] = sum(1 for r in rows if r["c"].status == key)
    return templates.TemplateResponse(request, "spear.html", {
        "rows": rows,
        "counts": counts,
        "ttl_hours": settings.SPEAR_TTL_HOURS,
    })


@router.get("/dashboard/login", response_class=HTMLResponse)
async def login_form(request: Request, error: str = ""):
    return templates.TemplateResponse(request, "login.html", {"error": error})

@router.post("/dashboard/login")
async def login_submit(username: str = Form(...), password: str = Form(...)):
    if not _check(username, password):
        return RedirectResponse(url="/dashboard/login?error=Kredensial+salah", status_code=303)
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    resp = RedirectResponse(url="/dashboard", status_code=303)
    resp.set_cookie(AUTH_COOKIE, token, httponly=True, samesite="lax", max_age=86400 * 7)
    return resp

@router.get("/dashboard/logout")
async def dashboard_logout(response: Response):
    response = RedirectResponse(url="/dashboard/login", status_code=303)
    response.delete_cookie(AUTH_COOKIE)
    return response

@router.get("/dashboard/ws-token")
async def dashboard_ws_token(_=Depends(require_auth)):
    token = base64.b64encode(f"{settings.DASHBOARD_USER}:{settings.DASHBOARD_PASS}".encode()).decode()
    return {"token": token}

@router.delete("/dashboard/session/{session_id}")
async def delete_session(session_id: str, confirm: bool = False, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    """Hapus satu sesi beserta semua data turunannya. Wajib ?confirm=true."""
    if not confirm:
        raise HTTPException(status_code=400, detail="confirmation required: pass ?confirm=true")
    _delete_session(db, session_id)
    return {"ok": True, "deleted": session_id}


@router.post("/dashboard/session/{session_id}/delete")
async def delete_session_form(session_id: str, confirm: bool = False, db: DBSession = Depends(get_db), _=Depends(require_auth)):
    """Form-friendly variant of DELETE (HTML forms cannot send DELETE)."""
    if not confirm:
        raise HTTPException(status_code=400, detail="confirmation required: pass ?confirm=true")
    _delete_session(db, session_id)
    return RedirectResponse(url="/dashboard", status_code=303)

@router.websocket("/ws")
async def dashboard_events(websocket: WebSocket, token: str | None = None):
    if not _check_ws_token(token):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    await subscribe(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await unsubscribe(websocket)

