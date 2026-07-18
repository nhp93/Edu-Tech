"""
Review Service
--------------
Asynchronous consumer of the `learning-events` Kafka topic. It builds and
maintains a per-student "redo" list in PostgreSQL (an event-sourced read
model), completely decoupled from the request path:

  answer.wrong / topic.confused -> upsert the problem into review_items
  answer.correct                -> mark that problem resolved (mastered later)
  session.ended                 -> schedule the student's open items for tomorrow

A background cron also runs hourly as a safety net: any unresolved item left
from a previous day that was never scheduled gets a review date, so students
who forget to press "End session" still get their redo list.

The frontend reads GET /review to show what to practice again, and POSTs
/review/resolve when the student gets an item right or marks it understood.

Run standalone:
    uvicorn main:app --host 0.0.0.0 --port 8005
"""
import os
import json
import asyncio
from contextlib import asynccontextmanager
from datetime import date, timedelta

import psycopg
from aiokafka import AIOKafkaConsumer
from fastapi import FastAPI
from pydantic import BaseModel

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://calc:calc@localhost:5432/calc")
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
TOPIC = "learning-events"


def init_db():
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS review_items (
                id             SERIAL PRIMARY KEY,
                user_email     TEXT NOT NULL,
                grade          INT,
                expression     TEXT NOT NULL,
                prompt         TEXT,
                correct_answer DOUBLE PRECISION,
                reason         TEXT,          -- 'wrong' | 'confused'
                note           TEXT,
                times_missed   INT DEFAULT 1,
                resolved       BOOLEAN DEFAULT FALSE,
                review_date    DATE,
                created_at     TIMESTAMPTZ DEFAULT now(),
                last_seen      TIMESTAMPTZ DEFAULT now()
            )
        """)
        # One open row per (student, problem); repeats just bump times_missed.
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS review_items_user_expr
            ON review_items (user_email, expression)
        """)
        conn.commit()


def handle_event(evt: dict):
    etype = evt.get("type")
    user = evt.get("user")
    if not user:
        return
    with psycopg.connect(DATABASE_URL) as conn:
        if etype in ("answer.wrong", "topic.confused"):
            reason = "wrong" if etype == "answer.wrong" else "confused"
            conn.execute(
                """INSERT INTO review_items
                   (user_email, grade, expression, prompt, correct_answer, reason, note)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (user_email, expression) DO UPDATE SET
                     times_missed = review_items.times_missed + 1,
                     resolved     = FALSE,
                     reason       = EXCLUDED.reason,
                     note         = COALESCE(EXCLUDED.note, review_items.note),
                     last_seen    = now()""",
                (user, evt.get("grade"), evt["expression"], evt.get("prompt"),
                 evt.get("correct_answer"), reason, evt.get("note")),
            )
        elif etype == "answer.correct":
            # Got a previously-missed problem right -> it's mastered, clear it.
            conn.execute(
                "UPDATE review_items SET resolved = TRUE "
                "WHERE user_email = %s AND expression = %s AND resolved = FALSE",
                (user, evt["expression"]),
            )
        elif etype == "session.ended":
            conn.execute(
                "UPDATE review_items SET review_date = %s "
                "WHERE user_email = %s AND resolved = FALSE AND review_date IS NULL",
                (date.today() + timedelta(days=1), user),
            )
        conn.commit()


async def consume():
    consumer = AIOKafkaConsumer(
        TOPIC, bootstrap_servers=KAFKA_BOOTSTRAP,
        group_id="review-service", auto_offset_reset="earliest",
    )
    for attempt in range(30):
        try:
            await consumer.start()
            break
        except Exception as e:  # noqa: BLE001
            print(f"[review] waiting for kafka ({attempt+1}): {e}")
            await asyncio.sleep(2)
    print("[review] consuming")
    try:
        async for msg in consumer:
            try:
                handle_event(json.loads(msg.value))
            except Exception as e:  # noqa: BLE001 - one bad event shouldn't kill the loop
                print(f"[review] event error: {e}")
    finally:
        await consumer.stop()


async def daily_cron():
    """Safety net for students who never press 'End session': schedule any
    leftover unresolved items from earlier days so they still show up to redo."""
    while True:
        await asyncio.sleep(3600)  # hourly
        try:
            with psycopg.connect(DATABASE_URL) as conn:
                conn.execute(
                    "UPDATE review_items SET review_date = %s "
                    "WHERE resolved = FALSE AND review_date IS NULL "
                    "AND last_seen::date < current_date",
                    (date.today(),),
                )
                conn.commit()
        except Exception as e:  # noqa: BLE001
            print(f"[review] cron error: {e}")


async def _retry_init():
    for attempt in range(30):
        try:
            init_db()
            return
        except Exception as e:  # noqa: BLE001
            print(f"[review] waiting for postgres ({attempt+1}): {e}")
            await asyncio.sleep(2)
    raise RuntimeError("postgres never became ready")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _retry_init()
    tasks = [asyncio.create_task(consume()), asyncio.create_task(daily_cron())]
    print("[review] ready")
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Review Service", lifespan=lifespan)


class ResolveBody(BaseModel):
    user_email: str
    expression: str


@app.get("/health")
def health():
    return {"status": "ok", "service": "review"}


@app.get("/review")
def get_review(user_email: str):
    """The student's open redo list, hardest-missed first."""
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            """SELECT expression, prompt, grade, correct_answer, reason,
                      times_missed, review_date
               FROM review_items
               WHERE user_email = %s AND resolved = FALSE
               ORDER BY times_missed DESC, last_seen DESC""",
            (user_email,),
        ).fetchall()
    items = [{
        "expression": r[0], "prompt": r[1], "grade": r[2],
        "correct_answer": r[3], "reason": r[4], "times_missed": r[5],
        "review_date": r[6].isoformat() if r[6] else None,
    } for r in rows]
    return {"items": items}


@app.post("/review/resolve")
def resolve(b: ResolveBody):
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            "UPDATE review_items SET resolved = TRUE "
            "WHERE user_email = %s AND expression = %s",
            (b.user_email, b.expression),
        )
        conn.commit()
    return {"ok": True}
