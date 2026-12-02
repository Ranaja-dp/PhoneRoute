
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from dotenv import load_dotenv

APP_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(APP_ROOT / ".env")
WEB_ROOT = APP_ROOT / "web"
DATA_DIR = Path(os.getenv("DATA_DIR", str(APP_ROOT / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "phoneroute.db")))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "change-me-now")
JWT_SECRET = os.getenv("JWT_SECRET", "development-secret-change-this-before-deployment-2026")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8080").rstrip("/")
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "12"))
CORS_ORIGINS = [v.strip() for v in os.getenv("CORS_ORIGINS", "").split(",") if v.strip()]
APP_ENV = os.getenv("APP_ENV", "development").lower()

@asynccontextmanager
async def lifespan(application: FastAPI):
    if APP_ENV == "production":
        if len(ADMIN_PASSWORD) < 16 or ADMIN_PASSWORD.startswith("CHANGE_ME") or ADMIN_PASSWORD == "change-me-now":
            raise RuntimeError("Set a unique ADMIN_PASSWORD of at least 16 characters before production deployment")
        if len(JWT_SECRET) < 32 or JWT_SECRET.startswith("CHANGE_ME") or JWT_SECRET.startswith("development-"):
            raise RuntimeError("Set a unique JWT_SECRET of at least 32 characters before production deployment")
    init_db()
    if APP_ENV != "production" and ADMIN_PASSWORD == "change-me-now":
        print("WARNING: Change ADMIN_PASSWORD before exposing PhoneRoute to the internet.")
    yield


app = FastAPI(title="PhoneRoute API", version="0.2.0", docs_url="/api/docs", redoc_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def db() -> Any:
    conn = connect_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                last_seen TEXT,
                last_lat REAL,
                last_lon REAL,
                last_accuracy REAL,
                last_speed REAL,
                last_bearing REAL,
                battery INTEGER
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                started_at TEXT,
                ended_at TEXT,
                destination_label TEXT,
                destination_lat REAL,
                destination_lon REAL,
                arrival_radius_m INTEGER NOT NULL DEFAULT 100,
                arrived_at TEXT,
                device_id TEXT REFERENCES devices(id),
                pairing_code_hash TEXT,
                pairing_expires_at TEXT,
                share_token_hash TEXT NOT NULL,
                last_alert TEXT
            );
            CREATE TABLE IF NOT EXISTS device_enrollments (
                id TEXT PRIMARY KEY,
                device_name TEXT NOT NULL,
                installation_secret_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                session_id TEXT REFERENCES sessions(id),
                device_id TEXT REFERENCES devices(id)
            );
            CREATE INDEX IF NOT EXISTS idx_device_enrollments_status ON device_enrollments(status, last_seen DESC);
            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                device_id TEXT NOT NULL REFERENCES devices(id),
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                accuracy REAL,
                speed REAL,
                bearing REAL,
                battery INTEGER,
                recorded_at TEXT NOT NULL,
                received_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_positions_session_time ON positions(session_id, recorded_at DESC);
            CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);
            """
        )


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def create_jwt(subject: str) -> str:
    header = b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = b64url(
        json.dumps(
            {"sub": subject, "iat": int(datetime.now(timezone.utc).timestamp()),
             "exp": int((datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_HOURS)).timestamp())},
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode()
    signature = hmac.new(JWT_SECRET.encode(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{b64url(signature)}"


def verify_jwt(token: str) -> str | None:
    try:
        header, payload, signature = token.split(".")
        signing_input = f"{header}.{payload}".encode()
        expected = b64url(hmac.new(JWT_SECRET.encode(), signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(expected, signature):
            return None
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(claims.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
            return None
        if claims.get("sub") != ADMIN_USERNAME:
            return None
        return str(claims["sub"])
    except Exception:
        return None


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def get_owner(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    subject = verify_jwt(authorization[7:].strip())
    if not subject:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")
    return subject


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class CreateSessionBody(BaseModel):
    name: str = Field(default="Phone delivery", min_length=1, max_length=80)
    destination_label: str | None = Field(default=None, max_length=120)
    destination_lat: float | None = Field(default=None, ge=-90, le=90)
    destination_lon: float | None = Field(default=None, ge=-180, le=180)
    arrival_radius_m: int = Field(default=120, ge=30, le=2000)

    @model_validator(mode="after")
    def destination_coordinates_are_a_pair(self):
        if (self.destination_lat is None) != (self.destination_lon is None):
            raise ValueError("Destination latitude and longitude must both be provided, or both be empty")
        return self


class PairBody(BaseModel):
    pairing_code: str = Field(min_length=4, max_length=20)
    device_name: str = Field(default="Android tracker", min_length=1, max_length=80)


class EnrollBody(BaseModel):
    installation_secret: str = Field(min_length=32, max_length=128)
    device_name: str = Field(default="Android device", min_length=1, max_length=80)


class EnrollmentStatusBody(BaseModel):
    installation_secret: str = Field(min_length=32, max_length=128)


class AssignDeviceBody(BaseModel):
    enrollment_id: str = Field(min_length=1, max_length=80)


class AssignExistingDeviceBody(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)


class PositionBody(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100_000)
    speed: float | None = Field(default=None, ge=0, le=500)
    bearing: float | None = Field(default=None, ge=0, le=360)
    battery: int | None = Field(default=None, ge=0, le=100)
    recorded_at: str | None = None


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: dict[str, set[WebSocket]] = {}
        self.lock = threading.Lock()

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        with self.lock:
            self.connections.setdefault(session_id, set()).add(websocket)

    def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        with self.lock:
            self.connections.get(session_id, set()).discard(websocket)

    async def broadcast(self, session_id: str, payload: dict[str, Any]) -> None:
        with self.lock:
            targets = list(self.connections.get(session_id, set()))
        stale: list[WebSocket] = []
        for socket in targets:
            try:
                await socket.send_json(payload)
            except Exception:
                stale.append(socket)
        for socket in stale:
            self.disconnect(session_id, socket)


manager = ConnectionManager()
_rate_buckets: dict[str, list[float]] = {}
_rate_lock = threading.Lock()


def enforce_rate_limit(scope: str, client_key: str, limit: int, window_seconds: int) -> None:
    now = time.monotonic()
    key = f"{scope}:{client_key}"
    with _rate_lock:
        recent = [stamp for stamp in _rate_buckets.get(key, []) if now - stamp < window_seconds]
        if len(recent) >= limit:
            _rate_buckets[key] = recent
            raise HTTPException(status_code=429, detail="Too many attempts. Please wait and try again.",
                                headers={"Retry-After": str(window_seconds)})
        recent.append(now)
        _rate_buckets[key] = recent


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "PhoneRoute", "version": "0.2.0"}


@app.post("/api/auth/login")
def login(body: LoginBody, request: Request) -> dict[str, Any]:
    client_key = request.client.host if request.client else "unknown"
    enforce_rate_limit("login", client_key, 10, 300)
    valid_user = hmac.compare_digest(body.username, ADMIN_USERNAME)
    valid_password = hmac.compare_digest(body.password, ADMIN_PASSWORD)
    if not (valid_user and valid_password):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    with _rate_lock:
        _rate_buckets.pop(f"login:{client_key}", None)
    return {"access_token": create_jwt(body.username), "token_type": "bearer", "expires_in": TOKEN_TTL_HOURS * 3600}


@app.post("/api/sessions")
def create_session(body: CreateSessionBody, _: str = Depends(get_owner)) -> dict[str, Any]:
    session_id = secrets.token_urlsafe(12)
    share_token = secrets.token_urlsafe(24)
    created = now_iso()
    status = "awaiting_device"
    with db() as conn:
        conn.execute(
            """INSERT INTO sessions (id,name,status,created_at,destination_label,destination_lat,
               destination_lon,arrival_radius_m,share_token_hash)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (session_id, body.name, status, created, body.destination_label,
             body.destination_lat, body.destination_lon, body.arrival_radius_m, digest(share_token)),
        )
    return {
        "id": session_id, "name": body.name, "status": status,
        "share_url": f"{PUBLIC_BASE_URL}/?share={quote(share_token)}",
        "created_at": created,
    }


def session_to_dict(row: sqlite3.Row, include_share: bool = False) -> dict[str, Any]:
    latest = None
    if "last_seen" in row.keys() and row["last_seen"] is not None:
        latest = {
            "latitude": row["last_lat"], "longitude": row["last_lon"],
            "accuracy": row["last_accuracy"], "speed": row["last_speed"],
            "bearing": row["last_bearing"], "battery": row["battery"],
            "recorded_at": row["last_seen"],
        }
    result = {
        "id": row["id"], "name": row["name"], "device_name": row["device_name"] if "device_name" in row.keys() else None, "status": row["status"],
        "created_at": row["created_at"], "started_at": row["started_at"],
        "ended_at": row["ended_at"], "destination_label": row["destination_label"],
        "destination_lat": row["destination_lat"], "destination_lon": row["destination_lon"],
        "arrival_radius_m": row["arrival_radius_m"], "arrived_at": row["arrived_at"],
        "last_position": latest,
    }
    if include_share:
        result["share_url"] = f"{PUBLIC_BASE_URL}/?share={quote(row['share_token'])}" if "share_token" in row.keys() else None
    return result


@app.get("/api/sessions")
def list_sessions(_: str = Depends(get_owner)) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            """SELECT s.*, d.name AS device_name,d.last_seen,d.last_lat,d.last_lon,d.last_accuracy,d.last_speed,d.last_bearing,d.battery
               FROM sessions s LEFT JOIN devices d ON d.id=s.device_id
               ORDER BY s.created_at DESC LIMIT 100"""
        ).fetchall()
    return [session_to_dict(row) for row in rows]


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str, _: str = Depends(get_owner)) -> dict[str, Any]:
    with db() as conn:
        row = conn.execute(
            """SELECT s.*,d.name AS device_name,d.last_seen,d.last_lat,d.last_lon,d.last_accuracy,d.last_speed,d.last_bearing,d.battery
               FROM sessions s LEFT JOIN devices d ON d.id=s.device_id WHERE s.id=?""", (session_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    return session_to_dict(row)


@app.get("/api/sessions/{session_id}/history")
def get_history(session_id: str, limit: int = Query(default=1500, ge=1, le=5000), _: str = Depends(get_owner)) -> list[dict[str, Any]]:
    with db() as conn:
        exists = conn.execute("SELECT id FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Session not found")
        rows = conn.execute(
            "SELECT latitude,longitude,accuracy,speed,bearing,battery,recorded_at,received_at FROM positions WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


@app.post("/api/sessions/{session_id}/share-link")
async def rotate_share_link(session_id: str, _: str = Depends(get_owner)) -> dict[str, str]:
    share_token = secrets.token_urlsafe(24)
    with db() as conn:
        row = conn.execute("SELECT status FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not row or row["status"] == "ended":
            raise HTTPException(status_code=404, detail="Session not found or already ended")
        conn.execute("UPDATE sessions SET share_token_hash=? WHERE id=?", (digest(share_token), session_id))
    await manager.broadcast(session_id, {"type": "share_revoked"})
    return {"share_url": f"{PUBLIC_BASE_URL}/?share={quote(share_token)}"}


@app.post("/api/sessions/{session_id}/end")
async def end_session(session_id: str, _: str = Depends(get_owner)) -> dict[str, str]:
    with db() as conn:
        row = conn.execute("SELECT id,device_id FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Session not found")
        conn.execute("UPDATE sessions SET status='ended',ended_at=? WHERE id=?", (now_iso(), session_id))
    await manager.broadcast(session_id, {"type": "status", "status": "ended"})
    return {"status": "ended"}


@app.post("/api/pair")
def pair_device(body: PairBody, request: Request) -> dict[str, str]:
    client_key = request.client.host if request.client else "unknown"
    enforce_rate_limit("pair", client_key, 10, 60)
    code_hash = digest(body.pairing_code.upper().strip())
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE pairing_code_hash=? AND status='awaiting_device'", (code_hash,)
        ).fetchone()
        if not row or not row["pairing_expires_at"] or row["pairing_expires_at"] < now_iso():
            raise HTTPException(status_code=400, detail="Pairing code is invalid, expired, or already used")
        device_id = secrets.token_urlsafe(12)
        device_token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO devices (id,name,token_hash,created_at) VALUES (?,?,?,?)",
            (device_id, body.device_name, digest(device_token), now_iso()),
        )
        conn.execute(
            "UPDATE sessions SET device_id=?,status='ready',pairing_code_hash=NULL,pairing_expires_at=NULL WHERE id=?",
            (device_id, row["id"]),
        )
    return {"device_id": device_id, "device_token": device_token, "session_id": row["id"], "status": "paired"}


@app.post("/api/device/enroll")
def enroll_device(body: EnrollBody, request: Request) -> dict[str, Any]:
    client_key = request.client.host if request.client else "unknown"
    enforce_rate_limit("enroll", client_key, 30, 60)
    secret_hash = digest(body.installation_secret)
    created = now_iso()
    with db() as conn:
        row = conn.execute(
            "SELECT id,status,session_id FROM device_enrollments WHERE installation_secret_hash=?",
            (secret_hash,),
        ).fetchone()
        if row:
            if row["status"] == "revoked":
                raise HTTPException(status_code=403, detail="This app installation has been revoked")
            conn.execute(
                "UPDATE device_enrollments SET device_name=?,last_seen=? WHERE id=?",
                (body.device_name, created, row["id"]),
            )
            return {"enrollment_id": row["id"], "status": row["status"], "session_id": row["session_id"]}
        enrollment_id = secrets.token_urlsafe(12)
        conn.execute(
            """INSERT INTO device_enrollments
               (id,device_name,installation_secret_hash,created_at,last_seen,status)
               VALUES (?,?,?,?,?,'pending')""",
            (enrollment_id, body.device_name, secret_hash, created, created),
        )
    return {"enrollment_id": enrollment_id, "status": "pending", "session_id": None}


@app.post("/api/device/enroll/status")
def enrollment_status(body: EnrollmentStatusBody, request: Request) -> dict[str, Any]:
    client_key = request.client.host if request.client else "unknown"
    enforce_rate_limit("enroll_status", client_key, 30, 60)
    secret_hash = digest(body.installation_secret)
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM device_enrollments WHERE installation_secret_hash=?",
            (secret_hash,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="This installation is not registered")
        conn.execute("UPDATE device_enrollments SET last_seen=? WHERE id=?", (now_iso(), row["id"]))
        if row["status"] == "revoked":
            return {"status": "revoked"}
        if row["status"] != "approved" or not row["device_id"] or not row["session_id"]:
            return {"status": "pending", "enrollment_id": row["id"]}
        device_token = secrets.token_urlsafe(32)
        conn.execute(
            "UPDATE devices SET token_hash=? WHERE id=?",
            (digest(device_token), row["device_id"]),
        )
        return {
            "status": "approved",
            "device_token": device_token,
            "session_id": row["session_id"],
            "device_name": row["device_name"],
        }


@app.get("/api/device-enrollments/pending")
def pending_device_enrollments(_: str = Depends(get_owner)) -> list[dict[str, Any]]:
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    with db() as conn:
        rows = conn.execute(
            """SELECT id,device_name,created_at,last_seen FROM device_enrollments
               WHERE status='pending' AND last_seen>=? ORDER BY last_seen DESC LIMIT 50""",
            (cutoff,),
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/devices/available")
def available_devices(_: str = Depends(get_owner)) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            """SELECT d.id,d.name AS device_name,d.created_at,d.last_seen
               FROM devices d
               WHERE NOT EXISTS (
                   SELECT 1 FROM sessions s WHERE s.device_id=d.id AND s.status!='ended'
               )
               ORDER BY COALESCE(d.last_seen,d.created_at) DESC LIMIT 50"""
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/sessions/{session_id}/assign-existing-device")
def assign_existing_device(
    session_id: str, body: AssignExistingDeviceBody, _: str = Depends(get_owner)
) -> dict[str, str]:
    with db() as conn:
        session = conn.execute("SELECT id,status,device_id FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not session or session["status"] == "ended":
            raise HTTPException(status_code=404, detail="Delivery session not found or ended")
        if session["device_id"]:
            raise HTTPException(status_code=409, detail="This delivery already has a device assigned")
        device = conn.execute("SELECT id,name FROM devices WHERE id=?", (body.device_id,)).fetchone()
        if not device:
            raise HTTPException(status_code=404, detail="Saved device not found")
        busy = conn.execute(
            "SELECT id FROM sessions WHERE device_id=? AND status!='ended' LIMIT 1",
            (body.device_id,),
        ).fetchone()
        if busy:
            raise HTTPException(status_code=409, detail="This phone is already assigned to another active delivery")
        conn.execute(
            """UPDATE sessions SET device_id=?,status='ready',pairing_code_hash=NULL,
               pairing_expires_at=NULL WHERE id=?""",
            (body.device_id, session_id),
        )
    return {"status": "assigned", "session_id": session_id, "device_name": device["name"]}


@app.post("/api/sessions/{session_id}/assign-device")
def assign_enrolled_device(
    session_id: str, body: AssignDeviceBody, _: str = Depends(get_owner)
) -> dict[str, str]:
    with db() as conn:
        session = conn.execute("SELECT id,status,device_id FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not session or session["status"] == "ended":
            raise HTTPException(status_code=404, detail="Delivery session not found or ended")
        if session["device_id"]:
            raise HTTPException(status_code=409, detail="This delivery already has a device assigned")
        enrollment = conn.execute(
            "SELECT id,device_name,status FROM device_enrollments WHERE id=?",
            (body.enrollment_id,),
        ).fetchone()
        if not enrollment or enrollment["status"] != "pending":
            raise HTTPException(status_code=409, detail="This phone is no longer waiting for approval")
        device_id = secrets.token_urlsafe(12)
        placeholder_token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO devices (id,name,token_hash,created_at) VALUES (?,?,?,?)",
            (device_id, enrollment["device_name"], digest(placeholder_token), now_iso()),
        )
        conn.execute(
            """UPDATE sessions SET device_id=?,status='ready',pairing_code_hash=NULL,
               pairing_expires_at=NULL WHERE id=?""",
            (device_id, session_id),
        )
        conn.execute(
            """UPDATE device_enrollments SET status='approved',session_id=?,device_id=?
               WHERE id=?""",
            (session_id, device_id, body.enrollment_id),
        )
    return {"status": "assigned", "session_id": session_id, "device_name": enrollment["device_name"]}


def get_device(authorization: str | None) -> sqlite3.Row:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Device token required")
    token_hash = digest(authorization[7:].strip())
    with db() as conn:
        device = conn.execute("SELECT * FROM devices WHERE token_hash=?", (token_hash,)).fetchone()
    if not device:
        raise HTTPException(status_code=401, detail="Invalid device token")
    return device


@app.post("/api/ingest")
async def ingest_position(body: PositionBody, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    device = get_device(authorization)
    received = now_iso()
    recorded = body.recorded_at or received
    with db() as conn:
        session = conn.execute(
            "SELECT * FROM sessions WHERE device_id=? AND status!='ended' ORDER BY created_at DESC LIMIT 1", (device["id"],)
        ).fetchone()
        if not session or session["status"] == "ended":
            raise HTTPException(status_code=409, detail="This delivery session has ended")
        conn.execute(
            """INSERT INTO positions (session_id,device_id,latitude,longitude,accuracy,speed,bearing,battery,recorded_at,received_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (session["id"], device["id"], body.latitude, body.longitude, body.accuracy,
             body.speed, body.bearing, body.battery, recorded, received),
        )
        conn.execute(
            """UPDATE devices SET last_seen=?,last_lat=?,last_lon=?,last_accuracy=?,last_speed=?,last_bearing=?,battery=? WHERE id=?""",
            (received, body.latitude, body.longitude, body.accuracy, body.speed, body.bearing, body.battery, device["id"]),
        )
        status = session["status"]
        arrived = session["arrived_at"]
        if not session["started_at"]:
            conn.execute("UPDATE sessions SET started_at=?,status='active' WHERE id=?", (received, session["id"]))
            status = "active"
        arrival_accuracy_ok = body.accuracy is None or body.accuracy <= max(50, session["arrival_radius_m"])
        if (session["destination_lat"] is not None and session["destination_lon"] is not None
                and not arrived and arrival_accuracy_ok):
            distance = haversine_m(body.latitude, body.longitude, session["destination_lat"], session["destination_lon"])
            if distance <= session["arrival_radius_m"]:
                arrived = received
                status = "arrived"
                conn.execute("UPDATE sessions SET arrived_at=?,status='arrived' WHERE id=?", (received, session["id"]))
        payload = {
            "type": "position", "session_id": session["id"], "status": status,
            "position": {"latitude": body.latitude, "longitude": body.longitude,
                          "accuracy": body.accuracy, "speed": body.speed, "bearing": body.bearing,
                          "battery": body.battery, "recorded_at": recorded, "received_at": received},
        }
    await manager.broadcast(session["id"], payload)
    return {"accepted": True, "session_id": session["id"], "status": status}


@app.post("/api/device/stop")
async def device_stop(authorization: str | None = Header(default=None)) -> dict[str, str]:
    device = get_device(authorization)
    with db() as conn:
        row = conn.execute("SELECT id FROM sessions WHERE device_id=? AND status!='ended' ORDER BY created_at DESC LIMIT 1", (device["id"],)).fetchone()
        if row:
            conn.execute("UPDATE sessions SET status='ended',ended_at=? WHERE id=?", (now_iso(), row["id"]))
    if row:
        await manager.broadcast(row["id"], {"type": "status", "status": "ended"})
    return {"status": "ended"}


def public_payload(share_token: str) -> dict[str, Any]:
    with db() as conn:
        row = conn.execute(
            """SELECT s.*,d.name AS device_name,d.last_seen,d.last_lat,d.last_lon,d.last_accuracy,d.last_speed,d.last_bearing,d.battery
               FROM sessions s LEFT JOIN devices d ON d.id=s.device_id WHERE s.share_token_hash=?""",
            (digest(share_token),),
        ).fetchone()
        if not row or row["status"] == "ended":
            raise HTTPException(status_code=404, detail="Tracking link not found or session has ended")
        session = session_to_dict(row)
        history = conn.execute(
            "SELECT latitude,longitude,accuracy,speed,bearing,battery,recorded_at FROM positions WHERE session_id=? ORDER BY id DESC LIMIT 1000",
            (row["id"],),
        ).fetchall()
    session["history"] = [dict(item) for item in reversed(history)]
    return session


@app.get("/api/public/{share_token}")
def get_public_session(share_token: str) -> dict[str, Any]:
    return public_payload(share_token)


@app.websocket("/ws/{session_id}")
async def websocket_session(websocket: WebSocket, session_id: str, token: str = Query(default="")) -> None:
    owner_ok = verify_jwt(token) is not None
    share_ok = False
    if not owner_ok and token:
        with db() as conn:
            session = conn.execute("SELECT share_token_hash FROM sessions WHERE id=?", (session_id,)).fetchone()
        share_ok = bool(session and hmac.compare_digest(session["share_token_hash"], digest(token)))
    if not (owner_ok or share_ok):
        await websocket.close(code=1008)
        return
    with db() as conn:
        exists = conn.execute("SELECT id FROM sessions WHERE id=?", (session_id,)).fetchone()
    if not exists:
        await websocket.close(code=1008)
        return
    await manager.connect(session_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(session_id, websocket)
    except Exception:
        manager.disconnect(session_id, websocket)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_ROOT / "index.html")


app.mount("/assets", StaticFiles(directory=WEB_ROOT), name="assets")

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]