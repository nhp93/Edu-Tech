"""
Auth Service
------------
Handles sign up, sign in, and JWT issuance. Uses SQLite for simplicity
(swap for Postgres later if this grows). Passwords are hashed with bcrypt,
never stored in plain text.

Run standalone:
    uvicorn main:app --reload --port 8002
"""
import sqlite3
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import FastAPI, HTTPException
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr

app = FastAPI(title="Auth Service")

DB_PATH = os.environ.get("AUTH_DB_PATH", "auth.db")
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret-change-me")
JWT_ALGO = "HS256"
JWT_EXPIRE_MINUTES = 60 * 24  # 1 day

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            grade_level INTEGER DEFAULT 7
        )
    """)
    return conn


class SignUpRequest(BaseModel):
    email: EmailStr
    password: str
    grade_level: int = 7  # helps the AI Tutor pick explanation difficulty


class SignInRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


def create_token(user_id: int, email: str, grade_level: int) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "grade_level": grade_level,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


@app.get("/health")
def health():
    return {"status": "ok", "service": "auth"}


@app.post("/signup", response_model=TokenResponse)
def sign_up(req: SignUpRequest):
    conn = get_db()
    try:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (req.email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Email already registered")

        password_hash = pwd_context.hash(req.password)
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, grade_level) VALUES (?, ?, ?)",
            (req.email, password_hash, req.grade_level),
        )
        conn.commit()
        user_id = cur.lastrowid
        return TokenResponse(access_token=create_token(user_id, req.email, req.grade_level))
    finally:
        conn.close()


@app.post("/signin", response_model=TokenResponse)
def sign_in(req: SignInRequest):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, password_hash, grade_level FROM users WHERE email = ?", (req.email,)
        ).fetchone()
        if not row or not pwd_context.verify(req.password, row[1]):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        user_id, _, grade_level = row
        return TokenResponse(access_token=create_token(user_id, req.email, grade_level))
    finally:
        conn.close()


@app.get("/verify")
def verify_token(token: str):
    """Used by the API Gateway to check a token is valid before forwarding requests."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        return {"valid": True, "user": payload}
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
