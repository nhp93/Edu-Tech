"""
Calculator Service
------------------
Wraps the tokenizer -> shunting-yard -> evaluator engine behind a small
FastAPI app. Returns both the final result and the RPN steps, since the
AI Tutor service needs the steps to explain the calculation.

Run standalone (for local testing, no gateway):
    uvicorn main:app --reload --port 8001
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src.lexer import lex
from src.shunting import to_rpn
from src.evaluator import evaluate
from src import practice
from include.errors import ParseError

app = FastAPI(title="Calculator Service")


class EvalRequest(BaseModel):
    expression: str


class EvalResponse(BaseModel):
    expression: str
    result: float           # int-valued results still show cleanly (e.g. 11 not 11.0) client-side
    rpn_steps: list[str]    # human-readable RPN tokens, e.g. ["3", "4", "2", "*", "+"]


# ---------- Practice mode ----------

class GenerateRequest(BaseModel):
    grade: int = 1          # 1..9
    level: int = 0          # intensity within the grade, 0..4


class GenerateResponse(BaseModel):
    prompt: str | None = None   # word-problem text, if any (else show expression)
    expression: str
    grade: int
    level: int
    answer: float           # the ground-truth answer; the gateway strips this
                            # before it reaches the student's browser


class GradeRequest(BaseModel):
    expression: str
    student_answer: float


class GradeResponse(BaseModel):
    correct: bool
    correct_answer: float
    rpn_steps: list[str]


@app.get("/health")
def health():
    return {"status": "ok", "service": "calculator"}


@app.post("/evaluate", response_model=EvalResponse)
def evaluate_expression(req: EvalRequest):
    try:
        tokens = lex(req.expression)
        rpn = to_rpn(tokens)
        result = evaluate(rpn)
    except ParseError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Turn RPN tokens into readable strings for the tutor service to narrate
    rpn_steps = []
    for tk in rpn:
        if tk.type.name == "NUM":
            # show "3" instead of "3.0" when the value is a whole number
            v = tk.value
            rpn_steps.append(str(int(v)) if float(v).is_integer() else str(v))
        else:
            rpn_steps.append(tk.op)

    return EvalResponse(expression=req.expression, result=result, rpn_steps=rpn_steps)


@app.post("/practice/generate", response_model=GenerateResponse)
def practice_generate(req: GenerateRequest):
    """Generate a randomized problem for the requested grade + intensity."""
    problem = practice.generate(req.grade, req.level)
    return GenerateResponse(**problem)


@app.post("/practice/grade", response_model=GradeResponse)
def practice_grade(req: GradeRequest):
    """Grade a student's answer against the true value of the expression."""
    try:
        outcome = practice.grade(req.expression, req.student_answer)
    except ParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return GradeResponse(**outcome)
