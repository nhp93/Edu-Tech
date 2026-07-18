"""
Progress Service
----------------
Records every practice attempt in PostgreSQL and publishes learning events
to Kafka (topic `learning-events`). It is the source of truth for what a
student did; the Review Service consumes the events asynchronously to build
the "redo tomorrow" list.

Events published (JSON on topic `learning-events`):
  answer.correct  -> student got a problem right
  answer.wrong    -> student got a problem wrong   (becomes a review item)
  topic.confused  -> student tapped "I don't get it" (becomes a review item)
  session.ended   -> student finished a study session (schedules the review set)

Run standalone:
    uvicorn main:app --host 0.0.0.0 --port 8004
"""
import os
import json
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import psycopg
from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from pydantic import BaseModel

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://calc:calc@localhost:5432/calc")
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
TOPIC = "learning-events"

producer: AIOKafkaProducer | None = None


def init_db():
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS attempts (
                id             SERIAL PRIMARY KEY,
                user_email     TEXT NOT NULL,
                grade          INT,
                expression     TEXT NOT NULL,
                prompt         TEXT,
                student_answer DOUBLE PRECISION,
                correct_answer DOUBLE PRECISION,
                is_correct     BOOLEAN,
                created_at     TIMESTAMPTZ DEFAULT now()
            )
        """)
        conn.commit()


async def _retry(fn, what):
    """Infra (Postgres/Kafka) may boot after us; retry a few times."""
    for attempt in range(30):
        try:
            await fn() if asyncio.iscoroutinefunction(fn) else fn()
            return
        except Exception as e:  # noqa: BLE001 - startup best-effort
            print(f"[progress] waiting for {what} ({attempt+1}): {e}")
            await asyncio.sleep(2)
    raise RuntimeError(f"{what} never became ready")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global producer
    await _retry(init_db, "postgres")
    producer = AIOKafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP)
    await _retry(producer.start, "kafka")
    print("[progress] ready")
    yield
    if producer:
        await producer.stop()


app = FastAPI(title="Progress Service", lifespan=lifespan)


async def publish(event: dict):
    event["ts"] = datetime.now(timezone.utc).isoformat()
    await producer.send_and_wait(TOPIC, json.dumps(event).encode("utf-8"))


# ---------- Models ----------

class AttemptBody(BaseModel):
    user_email: str
    grade: int = 1
    expression: str
    prompt: str | None = None
    student_answer: float
    correct_answer: float
    is_correct: bool


class ConfusedBody(BaseModel):
    user_email: str
    grade: int = 1
    expression: str
    prompt: str | None = None
    correct_answer: float | None = None
    note: str = ""


class SessionBody(BaseModel):
    user_email: str


# ---------- Routes ----------

@app.get("/health")
def health():
    return {"status": "ok", "service": "progress"}


@app.post("/attempt")
async def record_attempt(b: AttemptBody):
    """Log a graded attempt, then emit an event so the Review Service can react."""
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            """INSERT INTO attempts
               (user_email, grade, expression, prompt, student_answer, correct_answer, is_correct)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (b.user_email, b.grade, b.expression, b.prompt,
             b.student_answer, b.correct_answer, b.is_correct),
        )
        conn.commit()

    await publish({
        "type": "answer.correct" if b.is_correct else "answer.wrong",
        "user": b.user_email, "grade": b.grade, "expression": b.expression,
        "prompt": b.prompt, "correct_answer": b.correct_answer,
    })
    return {"ok": True}


@app.post("/confused")
async def mark_confused(b: ConfusedBody):
    """Student flagged a problem they don't understand -> queue it for review."""
    await publish({
        "type": "topic.confused",
        "user": b.user_email, "grade": b.grade, "expression": b.expression,
        "prompt": b.prompt, "correct_answer": b.correct_answer, "note": b.note,
    })
    return {"ok": True}


@app.post("/session/end")
async def end_session(b: SessionBody):
    """End of a study session -> schedule the unresolved items for tomorrow."""
    await publish({"type": "session.ended", "user": b.user_email})
    return {"ok": True}


@app.get("/progress/{user_email}")
def get_progress(user_email: str):
    with psycopg.connect(DATABASE_URL) as conn:
        row = conn.execute(
            """SELECT count(*),
                      count(*) FILTER (WHERE is_correct),
                      coalesce(max(grade), 1)
               FROM attempts WHERE user_email = %s""",
            (user_email,),
        ).fetchone()
    total, solved, max_grade = row[0], row[1], row[2]
    accuracy = round(solved / total * 100) if total else 0
    return {"total": total, "solved": solved, "accuracy": accuracy, "max_grade": max_grade}
