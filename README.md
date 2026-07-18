# Calc Tutor — Educational Tokenizing Calculator (Grades 1-9)

A learning app built around a real tokenizer/parser/evaluator engine, with
an AI tutor layered on top — packaged as a proper microservices stack. The
frontend is a single-page app with three tabs:

1. **Calculator** — the core engine (tokenizer → shunting-yard → evaluator)
   showing every step on a receipt tape, with an inline **Ask AI** corner so
   students can get an explanation without leaving the screen.
2. **Math Chat** — a standalone conversational tutor for any free-form math
   question, with answers tuned to the student's grade level.
3. **Practice Mode** — randomized problems that get harder as you go, instant
   grading, AI explanations of mistakes, and streak/badge progress tracking to
   keep middle-schoolers motivated.

## Architecture

```
Frontend (index.html)
        │
        ▼
   API Gateway (:8000)   <- the only service the frontend talks to
   │        │        │
   ▼        ▼        ▼
Auth      Calculator   AI Tutor
(:8002)   (:8001)      (:8003)
```

- **Frontend** — plain HTML/CSS/JS single-page app. Tab-based navigation
  between Calculator, Math Chat, and Practice with no page reloads. Session
  (JWT) and practice progress persist in `localStorage`.
- **API Gateway** — the single entry point. Validates JWTs (by calling Auth's
  `/verify`), then forwards requests to the right backend service. Injects the
  student's grade level into tutor calls, and strips the answer out of
  generated practice problems before they reach the browser.
- **Auth Service** — sign up / sign in, issues JWTs, stores users (SQLite),
  including each student's grade level (used to tune AI explanations).
- **Calculator Service** — the actual math engine: tokenizer → shunting-yard
  → evaluator. Deterministic, no AI involved. Returns the result *and* the
  RPN steps. Also generates and grades **Practice Mode** problems, reusing the
  same engine so the "correct" answer is never hand-rolled.
- **AI Tutor Service** — the AI layer. Explains a specific calculation
  (`/explain`), answers free-form math questions conversationally (`/chat`),
  and explains why a practice answer was wrong (`/practice-feedback`). It never
  does the arithmetic itself — ground-truth numbers always come from the
  Calculator Service — so it can't hand a student a wrong final answer.

## Setup

```bash
cp .env.example .env
# then edit .env: set a real JWT_SECRET and your ANTHROPIC_API_KEY
```

## Running locally (without Docker)

Each service needs its own terminal:

```bash
# 1. Auth service
cd auth-service
pip install -r requirements.txt --break-system-packages
uvicorn main:app --port 8002

# 2. Calculator service
cd calculator-service
pip install -r requirements.txt --break-system-packages
uvicorn main:app --port 8001

# 3. Tutor service (needs an Anthropic API key)
cd tutor-service
pip install -r requirements.txt --break-system-packages
export ANTHROPIC_API_KEY=your_key_here
uvicorn main:app --port 8003

# 4. Gateway
cd gateway
pip install -r requirements.txt --break-system-packages
uvicorn main:app --port 8000
```

Then open `frontend/index.html` in a browser.

## Running with Docker Compose (all 5 services at once)

```bash
cp .env.example .env   # fill in JWT_SECRET and ANTHROPIC_API_KEY first
docker compose up --build
```

Then open http://localhost:8080 in a browser (the frontend is now served by
its own nginx container too, not just opened as a local file).

## API flow (what happens when a student uses the app)

1. Student signs up with email + password + grade level → Gateway → Auth
   Service → JWT returned, stored in the browser.
2. **Calculator tab** — student types an expression, hits `=` → Gateway
   (checks JWT) → Calculator Service → returns `{ result, rpn_steps }` → shown
   on the receipt tape. Clicking **Ask AI** posts the same result to
   `/tutor/explain` for a grade-level explanation.
3. **Math Chat tab** — student sends a question → `/tutor/chat` (Gateway
   attaches grade level) → AI Tutor Service holds a grade-appropriate
   conversation, remembering the message history.
4. **Practice tab** — `/practice/generate` returns a problem at the student's
   current level (answer stripped by the gateway); the student answers →
   `/practice/grade` re-evaluates the expression on the server and returns
   right/wrong. On a miss, `/tutor/practice-feedback` explains the mistake.
   Streaks, solved-count, and badges are tracked client-side.

### Routes (all backend calls go through the Gateway on `:8000`)

| Route                       | Auth | Purpose                                   |
|-----------------------------|------|-------------------------------------------|
| `POST /auth/signup`         | –    | Create account, returns JWT               |
| `POST /auth/signin`         | –    | Sign in, returns JWT                      |
| `POST /calculator/evaluate` | ✓    | Evaluate an expression → result + steps   |
| `POST /tutor/explain`       | ✓    | Explain the last calculation              |
| `POST /tutor/chat`          | ✓    | Free-form conversational math tutoring    |
| `POST /practice/generate`   | ✓    | Generate a problem at a difficulty level  |
| `POST /practice/grade`      | ✓    | Grade an answer against the true value    |
| `POST /tutor/practice-feedback` | ✓ | Explain why a practice answer was wrong  |

## Testing

The calculator engine has a real pytest suite covering precedence, unary
operators, float/decimal arithmetic, division-by-zero, and malformed-input
error cases:

```bash
cd calculator-service
pip install -r requirements.txt --break-system-packages
pytest -v
```

## What's implemented

- Tokenizer, shunting-yard parser, evaluator — now with **decimal/float
  support** (e.g. `3.5 + 2.5`, `.5 * 4`), not just integers
- Int/int division truncates toward zero (bc/C-style); float division and
  modulo behave like normal float math
- Sign up / sign in with JWT, grade level stored per user; session persists
  across reloads
- Gateway routes + auth-checks every protected request
- Three-tab single-page frontend (Calculator / Math Chat / Practice), no
  full page reloads
- AI Tutor explains steps, chats free-form, and explains practice mistakes —
  all at the student's grade level, never computing the answer itself
- **Practice Mode**: server-generated randomized problems across 5 difficulty
  levels, instant server-side grading, difficulty that climbs with the
  student's streak, and streak/solved/badge progress tracking
- Full Docker Compose stack, including the frontend as its own container

## What's NOT implemented yet (next steps)

- Variables and functions (`x`, `sqrt`, `sin`)
- Server-side progress persistence (streaks/badges currently live in the
  browser's `localStorage`, so they're per-device)
- Production-grade auth (refresh tokens, rate limiting, password reset)
- Real deployment config (this Docker Compose setup is for local dev only)
- CI pipeline to run the test suite automatically on push
