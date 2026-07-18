"""
API Gateway
-----------
The ONLY service the frontend talks to directly. Routes requests to
whichever backend service handles them, and checks the JWT (via the
Auth Service's /verify endpoint) for any protected route.

Run standalone:
    uvicorn main:app --reload --port 8000
"""
import os

import httpx
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="API Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this in production
    allow_methods=["*"],
    allow_headers=["*"],
)

AUTH_URL = os.environ.get("AUTH_SERVICE_URL", "http://localhost:8002")
CALC_URL = os.environ.get("CALC_SERVICE_URL", "http://localhost:8001")
TUTOR_URL = os.environ.get("TUTOR_SERVICE_URL", "http://localhost:8003")
PROGRESS_URL = os.environ.get("PROGRESS_SERVICE_URL", "http://localhost:8004")
REVIEW_URL = os.environ.get("REVIEW_SERVICE_URL", "http://localhost:8005")


async def require_auth(authorization: str = Header(None)) -> dict:
    """Validates the Bearer token against the Auth Service. Returns the
    decoded user payload (id, email, grade_level) on success."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()

    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{AUTH_URL}/verify", params={"token": token})
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return resp.json()["user"]


# ---------- Auth passthrough (public routes) ----------

class SignUpBody(BaseModel):
    email: str
    password: str
    grade_level: int = 7


class SignInBody(BaseModel):
    email: str
    password: str


@app.post("/auth/signup")
async def signup(body: SignUpBody):
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{AUTH_URL}/signup", json=body.model_dump())
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.post("/auth/signin")
async def signin(body: SignInBody):
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{AUTH_URL}/signin", json=body.model_dump())
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


# ---------- Calculator (protected) ----------

class EvalBody(BaseModel):
    expression: str


@app.post("/calculator/evaluate")
async def evaluate(body: EvalBody, authorization: str = Header(None)):
    await require_auth(authorization)  # must be signed in to use the calculator
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{CALC_URL}/evaluate", json=body.model_dump())
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


# ---------- Practice mode (protected) ----------

class GenerateBody(BaseModel):
    grade: int = 1
    level: int = 0


class GradeBody(BaseModel):
    expression: str
    student_answer: float


@app.post("/practice/generate")
async def practice_generate(body: GenerateBody, authorization: str = Header(None)):
    await require_auth(authorization)
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{CALC_URL}/practice/generate", json=body.model_dump())
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    data = resp.json()
    # Never leak the answer to the browser -- grading happens server-side so a
    # student can't just read the answer out of the network tab.
    data.pop("answer", None)
    return data


@app.post("/practice/grade")
async def practice_grade(body: GradeBody, authorization: str = Header(None)):
    await require_auth(authorization)
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{CALC_URL}/practice/grade", json=body.model_dump())
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


# ---------- AI Tutor (protected) ----------

class ExplainBody(BaseModel):
    expression: str
    result: float
    rpn_steps: list[str]
    student_question: str = ""


@app.post("/tutor/explain")
async def explain(body: ExplainBody, authorization: str = Header(None)):
    user = await require_auth(authorization)
    payload = body.model_dump()
    payload["grade_level"] = user.get("grade_level", 7)  # pulled from the student's account

    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{TUTOR_URL}/explain", json=payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatBody(BaseModel):
    messages: list[ChatMessage]


@app.post("/tutor/chat")
async def chat(body: ChatBody, authorization: str = Header(None)):
    user = await require_auth(authorization)
    payload = body.model_dump()
    payload["grade_level"] = user.get("grade_level", 7)  # tune the tutor to the student

    async with httpx.AsyncClient(timeout=40) as client:
        resp = await client.post(f"{TUTOR_URL}/chat", json=payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


class FeedbackBody(BaseModel):
    expression: str
    correct_answer: float
    student_answer: float


@app.post("/tutor/practice-feedback")
async def practice_feedback(body: FeedbackBody, authorization: str = Header(None)):
    user = await require_auth(authorization)
    payload = body.model_dump()
    payload["grade_level"] = user.get("grade_level", 7)

    async with httpx.AsyncClient(timeout=40) as client:
        resp = await client.post(f"{TUTOR_URL}/practice-feedback", json=payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


# ---------- Progress & Review (protected) ----------
# The client never sends its own identity: the gateway takes user_email from
# the verified JWT and injects it, so a student can only touch their own data.

class ProgressAttemptBody(BaseModel):
    grade: int = 1
    expression: str
    prompt: str | None = None
    student_answer: float
    correct_answer: float
    is_correct: bool


class ProgressConfusedBody(BaseModel):
    grade: int = 1
    expression: str
    prompt: str | None = None
    correct_answer: float | None = None
    note: str = ""


class ReviewResolveBody(BaseModel):
    expression: str


@app.post("/progress/attempt")
async def progress_attempt(body: ProgressAttemptBody, authorization: str = Header(None)):
    user = await require_auth(authorization)
    payload = {**body.model_dump(), "user_email": user["email"]}
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{PROGRESS_URL}/attempt", json=payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.post("/progress/confused")
async def progress_confused(body: ProgressConfusedBody, authorization: str = Header(None)):
    user = await require_auth(authorization)
    payload = {**body.model_dump(), "user_email": user["email"]}
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{PROGRESS_URL}/confused", json=payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.post("/progress/session-end")
async def progress_session_end(authorization: str = Header(None)):
    user = await require_auth(authorization)
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{PROGRESS_URL}/session/end", json={"user_email": user["email"]})
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.get("/progress/me")
async def progress_me(authorization: str = Header(None)):
    user = await require_auth(authorization)
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{PROGRESS_URL}/progress/{user['email']}")
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.get("/review")
async def review_list(authorization: str = Header(None)):
    user = await require_auth(authorization)
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{REVIEW_URL}/review", params={"user_email": user["email"]})
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.post("/review/resolve")
async def review_resolve(body: ReviewResolveBody, authorization: str = Header(None)):
    user = await require_auth(authorization)
    payload = {"user_email": user["email"], "expression": body.expression}
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{REVIEW_URL}/review/resolve", json=payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.json().get("detail"))
    return resp.json()


@app.get("/health")
def health():
    return {"status": "ok", "service": "gateway"}
