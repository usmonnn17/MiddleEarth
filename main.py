"""
Chronicles of Arda — FastAPI Backend
====================================
Serves `middle_earth_chronicles.html` and provides SQLite-backed user
registration, login, logout, profile editing, and map landmark bookmarks.

Quick Start:
    pip install fastapi uvicorn
    uvicorn app:app --reload

Then open http://127.0.0.1:8000 in your browser.
"""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
from typing import Optional
from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Configuration & Database Setup
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
HTML_FILE = BASE_DIR / "middle_earth_chronicles.html"
DB_PATH = BASE_DIR / "arda_users.db"
SESSION_COOKIE_NAME = "arda_session"

app = FastAPI(title="Chronicles of Arda API", version="1.0.0")



def get_db() -> sqlite3.Connection:
    """Open a SQLite connection with row dictionary access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the users and sessions tables if they do not exist."""
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                username_lower TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                realm TEXT NOT NULL DEFAULT 'Gondor',
                title TEXT NOT NULL DEFAULT 'Chronicle Keeper',
                bio TEXT NOT NULL DEFAULT '',
                bookmarks TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            )
            """
            
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


init_db()


# ---------------------------------------------------------------------------
# Password Hashing & User Serialization Helpers
# ---------------------------------------------------------------------------
def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt_hex = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000
    )
    return f"{salt_hex}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt$hash string."""
    try:
        salt_hex, _ = stored_hash.split("$", 1)
    except ValueError:
        return False
    candidate = hash_password(password, salt=salt_hex)
    return secrets.compare_digest(candidate, stored_hash)


def serialize_user(row: sqlite3.Row) -> dict:
    """Convert a SQLite user row into a safe JSON-serializable dict."""
    try:
        bookmarks = json.loads(row["bookmarks"] or "[]")
    except json.JSONDecodeError:
        bookmarks = []
    return {
        "id": row["id"],
        "username": row["username"],
        "realm": row["realm"],
        "title": row["title"],
        "bio": row["bio"],
        "bookmarks": bookmarks,
        "created_at": row["created_at"],
    }


def get_user_by_session(token: Optional[str]) -> Optional[sqlite3.Row]:
    """Look up the logged-in user from the session cookie token."""
    if not token:
        return None
    with get_db() as conn:
        return conn.execute(
            """
            SELECT u.* FROM users u
            JOIN sessions s ON s.user_id = u.id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()


def create_session(user_id: int, response: Response) -> str:
    """Create a persistent session token and attach it as an HttpOnly cookie."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_id, now),
        )
        conn.commit()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,  # 7 days
    )
    return token


# ---------------------------------------------------------------------------
# Pydantic Request Schemas
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=30)
    password: str = Field(..., min_length=4, max_length=128)
    realm: str = Field(default="Gondor", max_length=40)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=30)
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    realm: str = Field(..., max_length=40)
    title: str = Field(default="Chronicle Keeper", max_length=40)
    bio: str = Field(default="", max_length=240)


class BookmarkToggleRequest(BaseModel):
    location_id: str = Field(..., min_length=1, max_length=40)


# ---------------------------------------------------------------------------
# Routes: Frontend & Authentication / User Page API
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def serve_homepage():
    """Serve the Chronicles of Arda single-file HTML application."""
    if not HTML_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="middle_earth_chronicles.html not found next to app.py",
        )
    return FileResponse(HTML_FILE)


@app.post("/api/register")
def register(payload: RegisterRequest, response: Response):
    """Register a new Chronicle Keeper account and start a logged-in session."""
    username = payload.username.strip()
    username_lower = username.lower()
    if len(username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters.")

    now = datetime.now(timezone.utc).isoformat()
    pw_hash = hash_password(payload.password)
    default_bookmarks = json.dumps(["minastirith", "rivendell"])

    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE username_lower = ?", (username_lower,)
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="That username is already taken.")

        cursor = conn.execute(
            """
            INSERT INTO users (username, username_lower, password_hash, realm, title, bio, bookmarks, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (username, username_lower, pw_hash, payload.realm, "Chronicle Keeper", "", default_bookmarks, now),
        )
        conn.commit()
        user_id = cursor.lastrowid
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    create_session(user_id, response)
    return {"user": serialize_user(user_row)}


@app.post("/api/login")
def login(payload: LoginRequest, response: Response):
    """Verify credentials and issue an HttpOnly session cookie."""
    username_lower = payload.username.strip().lower()
    with get_db() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE username_lower = ?", (username_lower,)
        ).fetchone()

    if not user_row or not verify_password(payload.password, user_row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    create_session(user_row["id"], response)
    return {"user": serialize_user(user_row)}


@app.post("/api/logout")
def logout(
    response: Response,
    arda_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    """Delete the active session from SQLite and clear the session cookie."""
    if arda_session:
        with get_db() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (arda_session,))
            conn.commit()
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"ok": True}


@app.get("/api/me")
def get_me(
    arda_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    """Return the currently authenticated user, or null if not logged in."""
    user_row = get_user_by_session(arda_session)
    return {"user": serialize_user(user_row) if user_row else None}


@app.put("/api/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    arda_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    """Update the logged-in user's sworn realm, title, and bio."""
    user_row = get_user_by_session(arda_session)
    if not user_row:
        raise HTTPException(status_code=401, detail="Please log in to update your profile.")

    with get_db() as conn:
        conn.execute(
            "UPDATE users SET realm = ?, title = ?, bio = ? WHERE id = ?",
            (payload.realm, payload.title.strip() or "Chronicle Keeper", payload.bio.strip(), user_row["id"]),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_row["id"],)).fetchone()

    return {"user": serialize_user(updated)}


@app.post("/api/bookmarks/toggle")
def toggle_bookmark(
    payload: BookmarkToggleRequest,
    arda_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    """Add or remove a map landmark ID from the logged-in user's saved bookmarks."""
    user_row = get_user_by_session(arda_session)
    if not user_row:
        raise HTTPException(status_code=401, detail="Please log in to save bookmarks.")

    try:
        bookmarks = json.loads(user_row["bookmarks"] or "[]")
    except json.JSONDecodeError:
        bookmarks = []

    if payload.location_id in bookmarks:
        bookmarks.remove(payload.location_id)
    else:
        bookmarks.append(payload.location_id)

    with get_db() as conn:
        conn.execute(
            "UPDATE users SET bookmarks = ? WHERE id = ?",
            (json.dumps(bookmarks), user_row["id"]),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_row["id"],)).fetchone()

    return {"user": serialize_user(updated)}