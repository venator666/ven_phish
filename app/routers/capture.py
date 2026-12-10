from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Request, Depends
from sqlalchemy.orm import Session as DBSession
from pydantic import BaseModel, field_validator
import aiofiles
import uuid
from datetime import datetime
from pathlib import Path

from app.database import SessionLocal
from app.models import Session as SessionModel, Camshot
from app.config import settings
from app.services.events import emit

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class GPSPayload(BaseModel):
    session_id: str
    lat: float | None = None
    lng: float | None = None
    accuracy: float | None = None
    source: str = "unknown"

    @field_validator("lat")
    @classmethod
    def _lat_range(cls, v):
        if v is not None and not -90 <= v <= 90:
            raise ValueError("lat out of range")
        return v

    @field_validator("lng")
    @classmethod
    def _lng_range(cls, v):
        if v is not None and not -180 <= v <= 180:
            raise ValueError("lng out of range")
        return v

@router.post("/capture/cam")
async def capture_cam(
    session_id: str = Form(...),
    file: UploadFile = File(...),
    db: DBSession = Depends(get_db),
):
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")

    camshot_dir = Path(settings.DATA_DIR) / "camshots" / session_id
    camshot_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{int(datetime.utcnow().timestamp() * 1000)}_{uuid.uuid4().hex[:8]}.jpg"
    filepath = camshot_dir / filename

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="file too large")

    async with aiofiles.open(filepath, "wb") as f:
        await f.write(content)

    width = height = None
    try:
        from PIL import Image
        with Image.open(filepath) as img:
            width, height = img.size
    except Exception:
        pass

    camshot = Camshot(session_id=session_id, path=str(filepath), width=width, height=height)
    is_first = db.query(Camshot).filter(Camshot.session_id == session_id).count() == 0
    db.add(camshot)
    session.last_seen = datetime.utcnow().isoformat()
    db.commit()

    await emit("camshot.created", session_id, {"camshot_id": camshot.id, "path": str(filepath), "first": is_first})
    return {"ok": True, "id": camshot.id}

def _client_ip(request: Request) -> str | None:
    """Real client IP, honouring reverse proxies (Cloudflare Tunnel etc.).

    Behind a tunnel ``request.client.host`` is 127.0.0.1, which would make
    ip-api geolocate the *server* instead of the target. Prefer the proxy
    headers, then fall back to the socket peer.
    """
    for header in ("cf-connecting-ip", "x-real-ip", "x-forwarded-for"):
        raw = request.headers.get(header)
        if not raw:
            continue
        # x-forwarded-for may be "client, proxy1, proxy2"
        candidate = raw.split(",")[0].strip()
        if candidate:
            return candidate
    return request.client.host if request.client else None


def _is_public_ip(ip: str) -> bool:
    import ipaddress
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (
        addr.is_private or addr.is_loopback or addr.is_link_local
        or addr.is_reserved or addr.is_multicast or addr.is_unspecified
    )


async def _ip_geolocate(ip: str) -> dict | None:
    """Best-effort reverse geolocation of a public IP.

    Tries several free providers over HTTPS (plus the HTTP-only ip-api) and
    returns the first successful answer as ``{"lat", "lng", "accuracy"}``,
    ordered most-accurate first, or ``None`` when every provider fails.
    """
    import httpx

    async def ipapi_is(client):
        r = await client.get(f"https://ipapi.is/json/{ip}")
        if r.status_code == 200:
            d = r.json()
            if d.get("lat") is not None and d.get("long") is not None:
                return {"lat": d["lat"], "lng": d["long"], "accuracy": None}

    async def ipwhois(client):
        r = await client.get(f"https://ipwho.is/{ip}")
        if r.status_code == 200:
            d = r.json()
            if d.get("success") and d.get("latitude") is not None:
                return {"lat": d["latitude"], "lng": d["longitude"], "accuracy": None}

    async def ipinfo(client):
        r = await client.get(
            f"https://ipinfo.io/{ip}/json", headers={"Accept": "application/json"}
        )
        if r.status_code == 200:
            d = r.json()
            loc = d.get("loc", "")
            if "," in loc:
                lat, lng = loc.split(",", 1)
                return {"lat": float(lat), "lng": float(lng), "accuracy": None}

    async def ip_api(client):
        # Free tier is HTTP only; ask for the fields we use.
        r = await client.get(
            f"http://ip-api.com/json/{ip}",
            params={"fields": "status,lat,lon,country,city,isp,timezone"},
        )
        if r.status_code == 200:
            d = r.json()
            if d.get("lat") is not None and d.get("lon") is not None:
                return {"lat": d["lat"], "lng": d["lon"], "accuracy": None}

    providers = (ipapi_is, ipwhois, ipinfo, ip_api)
    results: list[dict] = []
    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
            for provider in providers:
                try:
                    res = await provider(client)
                except Exception:
                    res = None
                if res:
                    results.append(res)
    except Exception:
        pass

    if not results:
        return None
    # All free providers are city-level; prefer the first (highest-accuracy
    # order above) and average nothing, since disagreement means one is wrong.
    return results[0]


@router.post("/capture/gps")
async def capture_gps(payload: GPSPayload, request: Request, db: DBSession = Depends(get_db)):
    from app.models import Location

    session = db.query(SessionModel).filter(SessionModel.id == payload.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")

    lat = payload.lat
    lng = payload.lng

    if payload.source == "ip" or (lat is None and lng is None):
        client_ip = _client_ip(request)
        # Private/loopback addresses cannot be geolocated; only query when we
        # have a routable IP.
        if client_ip and _is_public_ip(client_ip):
            geo = await _ip_geolocate(client_ip)
            if geo:
                lat = geo["lat"]
                lng = geo["lng"]
        source = "ip" if (lat is not None and lng is not None) else "unknown"
    else:
        source = payload.source

    # IP geolocation is city-level and repeats on every call: keep one row per
    # coordinate instead of one per request.  GPS fixes are always kept because
    # their accuracy can keep improving.  A failed lookup (no coordinate at
    # all) is folded into the last unknown row so retries don't pile up.
    last = (
        db.query(Location)
        .filter(Location.session_id == payload.session_id)
        .order_by(Location.id.desc())
        .first()
    )
    if last is not None and last.lat is None and lat is None:
        last.created_at = datetime.utcnow().isoformat()
        db.commit()
        return {"ok": True}
    if (
        source == "ip"
        and last is not None
        and last.source == "ip"
        and lat is not None
        and last.lat == lat
        and last.lng == lng
    ):
        last.created_at = datetime.utcnow().isoformat()
        db.commit()
        return {"ok": True}

    location = Location(
        session_id=payload.session_id,
        lat=lat,
        lng=lng,
        accuracy=payload.accuracy,
        source=source,
    )
    db.add(location)
    db.commit()

    await emit("location.created", payload.session_id, {"lat": lat, "lng": lng, "source": source})
    return {"ok": True}

@router.post("/session/fingerprint")
async def session_fingerprint(payload: dict, db: DBSession = Depends(get_db)):
    session_id = payload.get("session_id")
    fingerprint = payload.get("fingerprint")
    import json
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")
    session.fingerprint = json.dumps(fingerprint)
    db.commit()
    return {"ok": True}
