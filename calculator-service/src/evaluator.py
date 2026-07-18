"""
EVALUATOR (RPN tokens -> final value)

Rules:
- NUM tokens push their value onto a value stack (int or float)
- binary OP (+ - * / %) pop two values, apply, push result
- unary OP (` ~) pop one value, apply, push result
- at the end exactly one value should remain: the answer

Numeric semantics:
- If both operands of / or % are plain ints, division truncates toward
  zero (bc/C-style integer division), matching the original project.
- If either operand is a float, / and % behave like truncated float math
  (consistent with the integer case, rather than Python's floor-based %).
"""
from include.tokens import Token, TokType
from include.errors import ParseError


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def evaluate(rpn: list[Token]):
    stack: list = []

    for tk in rpn:
        if tk.type == TokType.NUM:
            stack.append(tk.value)

        elif tk.type == TokType.OP:
            if tk.op == "~":  # unary minus
                if not stack:
                    raise ParseError("malformed expression")
                stack.append(-stack.pop())
            elif tk.op == "`":  # unary plus
                if not stack:
                    raise ParseError("malformed expression")
                stack.append(+stack.pop())
            else:  # binary + - * / %
                if len(stack) < 2:
                    raise ParseError("malformed expression")
                b = stack.pop()
                a = stack.pop()
                both_int = _is_int(a) and _is_int(b)

                if tk.op == "+":
                    stack.append(a + b)
                elif tk.op == "-":
                    stack.append(a - b)
                elif tk.op == "*":
                    stack.append(a * b)
                elif tk.op == "/":
                    if b == 0:
                        raise ParseError("division by zero")
                    stack.append(int(a / b) if both_int else a / b)
                elif tk.op == "%":
                    if b == 0:
                        raise ParseError("division by zero")
                    quotient_trunc = int(a / b)  # truncate toward zero, like C
                    stack.append(a - b * quotient_trunc)
                elif tk.op == "^":
                    # Guard against runaway exponents (both a UX and a DoS concern)
                    if abs(b) > 256:
                        raise ParseError("exponent too large")
                    if a < 0 and not (_is_int(b) or float(b).is_integer()):
                        raise ParseError("can't raise a negative number to a fractional power")
                    try:
                        res = a ** b
                    except (OverflowError, ValueError):
                        raise ParseError("number too large")
                    if isinstance(res, complex):
                        raise ParseError("result is not a real number")
                    stack.append(res)
                else:
                    raise ParseError(f"unknown operator '{tk.op}'")
        else:
            raise ParseError("unexpected token in RPN stream")

    if len(stack) != 1:
        raise ParseError("malformed expression")

    return stack[0]
