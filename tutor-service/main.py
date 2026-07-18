"""
AI Tutor Service
----------------
The AI side of the app. It has three jobs, none of which involve doing the
math itself -- the ground-truth numbers always come from the Calculator
Service, so the tutor can't hand a student a wrong final answer:

  /explain           explain a specific calculation the student just did
                     (the calculator's "Ask AI" corner)
  /chat              free-form conversational math help, tuned to grade level
                     (the Math Chat tab)
  /practice-feedback explain WHY a practice answer was wrong and how to fix
                     the thinking, without simply restating the answer
                     (the Practice tab)

Each endpoint tailors its language to the student's grade level, which the
gateway pulls from the student's JWT and passes through.

Run standalone:
    uvicorn main:app --reload --port 8003
"""
import os

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="AI Tutor Service")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-4-6"


def grade_desc(grade_level: int) -> str:
    return {
        1: "a 1st grader (age ~6)",
        2: "a 2nd grader (age ~7)",
        3: "a 3rd grader (age ~8)",
        4: "a 4th grader (age ~9)",
        5: "a 5th grader (age ~10)",
        6: "a 6th grader (age ~11)",
        7: "a 7th grader (age ~12)",
        8: "an 8th grader (age ~13)",
        9: "a 9th grader (age ~14)",
    }.get(grade_level, "a middle school student")


async def call_claude(system: str, messages: list[dict], max_tokens: int = 500) -> str:
    """Single choke-point for every LLM call. Raises HTTPException on any
    misconfiguration or upstream failure so callers stay tiny."""
    if not ANTHROPIC_API_KEY:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not configured")

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            ANTHROPIC_URL,
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": MODEL,
                "max_tokens": max_tokens,
                "system": system,
                "messages": messages,
            },
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {resp.text}")

    data = resp.json()
    text = "".join(block.get("text", "") for block in data.get("content", []))
    return text.strip()


# ---------- /explain : narrate one calculation ----------

class ExplainRequest(BaseModel):
    expression: str
    result: float
    rpn_steps: list[str]
    grade_level: int = 7
    student_question: str = ""    # optional: "why is it not 14?"


class ExplainResponse(BaseModel):
    explanation: str


@app.post("/explain", response_model=ExplainResponse)
async def explain(req: ExplainRequest):
    who = grade_desc(req.grade_level)
    system = (
        f"You are a friendly, patient math tutor for {who}. Explain in simple, "
        f"encouraging language. Focus on the order of operations (PEMDAS/BODMAS) "
        f"when relevant. Never use jargon like 'RPN' or 'shunting-yard' -- the "
        f"student should never see internal terms. Keep it to 3-5 sentences."
    )
    user = (
        f"A student calculated: {req.expression} = {req.result}\n"
        f"The internal calculation steps were: {req.rpn_steps}\n\n"
        f"Explain step-by-step WHY the answer is {req.result}."
    )
    if req.student_question:
        user += f'\n\nThe student specifically asked: "{req.student_question}" -- address that directly.'

    text = await call_claude(system, [{"role": "user", "content": user}])
    return ExplainResponse(explanation=text)


# ---------- /chat : free-form conversational tutoring ----------

class ChatMessage(BaseModel):
    role: str      # "user" or "assistant"
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    grade_level: int = 7


class ChatResponse(BaseModel):
    reply: str


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not req.messages:
        raise HTTPException(status_code=400, detail="No messages provided")

    who = grade_desc(req.grade_level)
    system = (
        f"You are Calc Tutor, a warm, encouraging math tutor for {who}. "
        f"Help with any math question the student brings you -- arithmetic, "
        f"fractions, order of operations, word problems, basic algebra, "
        f"geometry, and so on. Explain ideas step by step in plain language "
        f"suited to {who}, using small concrete examples. When a student is "
        f"working on a problem, guide their thinking and check their "
        f"understanding rather than only dumping the final answer. Stay "
        f"focused on math and learning; if asked about something unrelated, "
        f"gently steer back to math. Keep replies concise (usually under "
        f"120 words) unless a fuller worked example is genuinely needed."
    )

    # Only user/assistant turns go to the model; the persona lives in `system`.
    messages = [
        {"role": m.role if m.role in ("user", "assistant") else "user", "content": m.content}
        for m in req.messages
    ]

    text = await call_claude(system, messages, max_tokens=600)
    return ChatResponse(reply=text)


# ---------- /practice-feedback : explain a wrong practice answer ----------

class FeedbackRequest(BaseModel):
    expression: str
    correct_answer: float
    student_answer: float
    grade_level: int = 7


class FeedbackResponse(BaseModel):
    feedback: str


@app.post("/practice-feedback", response_model=FeedbackResponse)
async def practice_feedback(req: FeedbackRequest):
    who = grade_desc(req.grade_level)
    system = (
        f"You are a kind, encouraging math tutor for {who}. A student just "
        f"missed a practice problem. Your job is to help them understand their "
        f"mistake and how to think about it next time -- NOT to shame them. Be "
        f"warm and brief (2-4 sentences). Focus on the likely misconception "
        f"(often the order of operations, or an arithmetic slip). Use simple "
        f"language with no jargon."
    )
    user = (
        f"The problem was: {req.expression}\n"
        f"The correct answer is {req.correct_answer}.\n"
        f"The student answered {req.student_answer}.\n\n"
        f"Explain gently what likely went wrong and how to get it right, then "
        f"encourage them to try the next one."
    )
    text = await call_claude(system, [{"role": "user", "content": user}], max_tokens=350)
    return FeedbackResponse(feedback=text)


@app.get("/health")
def health():
    return {"status": "ok", "service": "tutor"}
