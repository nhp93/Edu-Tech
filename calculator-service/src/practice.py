"""
PRACTICE PROBLEM GENERATOR + GRADER (Grades 1-9)

Generates randomized, grade-appropriate problems and grades a student's answer
against the ground truth. Both operations reuse the real calculator engine
(lexer -> shunting-yard -> evaluator), so the "correct" answer is always
computed by the exact same code that powers the calculator -- never hand-rolled.

A problem is one of two shapes:
  * a bare expression the student computes   (e.g. "3 + 4 * 5")
  * a word problem whose answer is a number  (e.g. "A box is 2 by 3 by 4.
    What is its volume?" -> graded against the hidden expression "2*3*4")
In both cases grading is numeric, so only topics that reduce to a single number
live here. Visual/conceptual topics (clocks, coordinate plane, angles) are
handled by Math Chat instead.

Grade -> topics (what each grade practices):
  1  add & subtract within 20
  2  2-digit add/subtract within 100 (regrouping); counting money (cents)
  3  times tables, simple division, fraction-of-a-whole, area & perimeter
  4  multi-digit multiplication, division, one-decimal add/subtract
  5  decimal arithmetic, volume of a box, fraction-of-a-whole with a numerator
  6  order of operations & parentheses
  7  negative numbers & squares
  8  powers combined with grouping
  9  tough multi-step expressions with powers

`level` (0..4) is an intensity dial within a grade -- the frontend raises it as
the student's streak grows, so problems get a little harder without leaving the
grade's topic set.

Every candidate is evaluated before being handed out; anything that isn't a
clean number (integer or <=2 decimal places) in a sensible range is discarded
and regenerated.
"""
import random

from src.lexer import lex
from src.shunting import to_rpn
from src.evaluator import evaluate
from include.errors import ParseError

MIN_GRADE = 1
MAX_GRADE = 9
MAX_INTENSITY = 4

# Answers stay friendly: no scary negatives, nothing gigantic.
_ANSWER_MIN = -200
_ANSWER_MAX = 10000


def _clean_result(expression: str):
    """Evaluate an expression and return its value only if it's a clean number
    a student could reasonably write: an integer, or a decimal with at most two
    places. Returns None on parse/eval errors or messy floats."""
    try:
        result = evaluate(to_rpn(lex(expression)))
    except ParseError:
        return None
    if isinstance(result, bool):
        return None
    if isinstance(result, int):
        return result
    if isinstance(result, float):
        if result.is_integer():
            return int(result)
        rounded = round(result, 2)
        if abs(rounded - result) < 1e-9:
            return rounded
    return None


# ---------------------------------------------------------------------------
# Per-grade drafts. Each returns (prompt_or_None, expression):
#   prompt is the word-problem text to show (None => show the expression).
#   expression is always what gets graded.
# ---------------------------------------------------------------------------

def _g1(level):
    r = random.randint
    if random.random() < 0.5:
        a = r(1, 12)
        b = r(1, 20 - a)          # keep the sum within 20
        return None, f"{a} + {b}"
    a = r(2, 20)
    b = r(1, a)                   # non-negative difference
    return None, f"{a} - {b}"


def _g2(level):
    r = random.randint
    k = random.random()
    if k < 0.4:
        a = r(15, 80)
        b = r(10, max(11, 100 - a))   # sum within ~100
        return None, f"{a} + {b}"
    if k < 0.75:
        a = r(30, 99)
        b = r(11, a)
        return None, f"{a} - {b}"
    # counting money -> total cents
    q, d, p = r(0, 3), r(0, 4), r(1, 9)
    return (f"You have {q} quarter(s), {d} dime(s) and {p} penny(ies). "
            f"How many cents in all?",
            f"{q}*25 + {d}*10 + {p}")


def _g3(level):
    r = random.randint
    k = random.random()
    if k < 0.3:
        return None, f"{r(2, 12)} * {r(2, 12)}"
    if k < 0.5:
        d, q = r(2, 12), r(2, 12)
        return None, f"{d * q} / {d}"
    if k < 0.7:
        parts = random.choice([2, 3, 4, 5])
        whole = parts * r(2, 10)
        return (f"What is 1/{parts} of {whole}?", f"{whole} / {parts}")
    if k < 0.85:
        w, h = r(2, 12), r(2, 12)
        return (f"A rectangle is {w} by {h}. What is its area?", f"{w} * {h}")
    w, h = r(2, 12), r(2, 12)
    return (f"What is the perimeter of a {w} by {h} rectangle?",
            f"2 * {w} + 2 * {h}")


def _g4(level):
    r = random.randint
    k = random.random()
    if k < 0.35:
        return None, f"{r(11, 40)} * {r(2, 9)}"       # multi-digit x 1-digit
    if k < 0.55:
        d, q = r(2, 9), r(11, 40)
        return None, f"{d * q} / {d}"
    if k < 0.8:
        a, b = r(11, 90) / 10, r(11, 90) / 10          # one decimal place
        op = random.choice(["+", "-"])
        if op == "-" and b > a:
            a, b = b, a
        return None, f"{a:.1f} {op} {b:.1f}"
    parts = random.choice([2, 3, 4, 5, 10])
    whole = parts * r(2, 12)
    return (f"What is 1/{parts} of {whole}?", f"{whole} / {parts}")


def _g5(level):
    r = random.randint
    k = random.random()
    if k < 0.3:
        a, b = r(11, 99) / 10, r(2, 9)                 # decimal x whole
        return None, f"{a:.1f} * {b}"
    if k < 0.5:
        a, b = r(100, 900) / 100, r(100, 900) / 100    # two-decimal add/sub
        op = random.choice(["+", "-"])
        if op == "-" and b > a:
            a, b = b, a
        return None, f"{a:.2f} {op} {b:.2f}"
    if k < 0.68:
        q, d = r(11, 80) / 10, r(2, 6)                 # clean-ish decimal quotient
        dividend = round(q * d, 1)
        return None, f"{dividend:.1f} / {d}"
    if k < 0.85:
        l, w, h = r(2, 8), r(2, 8), r(2, 6)
        return (f"A box is {l} by {w} by {h}. What is its volume?",
                f"{l} * {w} * {h}")
    parts = random.choice([2, 4, 5])
    num = r(1, parts - 1)
    whole = parts * r(2, 10)
    return (f"What is {num}/{parts} of {whole}?", f"{whole} * {num} / {parts}")


def _g6(level):
    r, ch = random.randint, random.choice
    a, b, c = r(2, 12), r(2, 10), r(2, 10)
    x = r(5, 15)
    y = r(1, x)
    z = r(2, 9)
    return None, ch([f"{a} + {b} * {c}", f"{a} * {b} - {c}", f"{a} * {b} + {c}",
                     f"({x} - {y}) * {z}", f"({x} + {y}) * {z}"])


def _g7(level):
    r, ch = random.randint, random.choice
    a, b, c = r(2, 15), r(6, 22), r(2, 9)
    base = r(2, 12)
    return None, ch([f"{a} - {b}", f"-{a} + {b}", f"{a} - {b} * {c}",
                     f"{base}^2 + {r(2, 20)}", f"{r(2, 8)}^2 - {r(2, 20)}"])


def _g8(level):
    r, ch = random.randint, random.choice
    x = r(3, 10)
    y = r(1, x)
    c = r(2, 9)
    base = r(2, 7)
    return None, ch([f"({x} + {y})^2", f"({x} - {y})^2 + {c}",
                     f"{base}^2 + {r(2, 10)} * {c}", f"{x}^2 - {y}^2"])


def _g9(level):
    r, ch = random.randint, random.choice
    x = r(3, 14)
    y = r(1, x)
    c, d = r(2, 9), r(2, 12)
    base = r(2, 6)
    return None, ch([f"({x} - {y})^2 + {c} * {d}", f"{x} * {y} - {base}^2 + {c}",
                     f"({x} + {y}) * {c} - {d}^2", f"{base}^2 * {c} - {x}"])


_GRADE_FUNCS = {1: _g1, 2: _g2, 3: _g3, 4: _g4, 5: _g5,
                6: _g6, 7: _g7, 8: _g8, 9: _g9}


def generate(grade: int, level: int = 0) -> dict:
    """Return a fresh problem for the given grade + intensity level as
    {prompt, expression, grade, level, answer}. `prompt` is None for bare
    expressions. The answer is included for the service to keep server-side;
    the gateway strips it before returning to the student."""
    grade = max(MIN_GRADE, min(MAX_GRADE, int(grade)))
    level = max(0, min(MAX_INTENSITY, int(level)))
    fn = _GRADE_FUNCS[grade]

    for _ in range(300):
        prompt, expr = fn(level)
        answer = _clean_result(expr)
        if answer is None:
            continue
        if not (_ANSWER_MIN <= answer <= _ANSWER_MAX):
            continue
        return {"prompt": prompt, "expression": expr, "grade": grade,
                "level": level, "answer": answer}

    # Extremely unlikely fallback so the endpoint never hangs or 500s.
    return {"prompt": None, "expression": "1 + 1", "grade": grade,
            "level": level, "answer": 2}


def grade(expression: str, student_answer: float) -> dict:
    """Grade a student's answer against the true value of the expression.
    Returns {correct, correct_answer, rpn_steps}. Raises ParseError if the
    expression itself is invalid (shouldn't happen for generated problems)."""
    rpn = to_rpn(lex(expression))
    truth = evaluate(rpn)

    rpn_steps = []
    for tk in rpn:
        if tk.type.name == "NUM":
            v = tk.value
            rpn_steps.append(str(int(v)) if float(v).is_integer() else str(v))
        else:
            rpn_steps.append(tk.op)

    # Tolerance covers float round-off (e.g. 14.1/3) and the 12 vs 12.0 case.
    correct = abs(float(student_answer) - float(truth)) < 1e-6
    truth_clean = int(truth) if float(truth).is_integer() else round(float(truth), 2)

    return {"correct": correct, "correct_answer": truth_clean, "rpn_steps": rpn_steps}
