"""
SHUNTING YARD (infix -> RPN tokens)
Ported from shunting.c.

Rules:
- Numbers go straight to output
- Operators: stack by precedence/associativity
- ( push to op stack, ) pop until (
- ( ) mismatch -> parse error

Precedence:
 3: unary, ` ~ (right-assoc)
 2: * / %      (left-assoc)
 1: + -        (left-assoc)
"""
from include.tokens import Token, TokType, Assoc
from include.errors import ParseError


def to_rpn(tokens: list[Token]) -> list[Token]:
    out_rpn: list[Token] = []
    stack: list[Token] = []

    for tk in tokens:
        if tk.type == TokType.NUM:
            out_rpn.append(tk)

        elif tk.type == TokType.OP:
            # pop while top has higher prec, or same prec and current is left-assoc
            while stack and stack[-1].type == TokType.OP and (
                (tk.assoc == Assoc.LEFT and stack[-1].prec >= tk.prec) or
                (tk.assoc == Assoc.RIGHT and stack[-1].prec > tk.prec)
            ):
                out_rpn.append(stack.pop())
            stack.append(tk)

        elif tk.type == TokType.LPAREN:
            stack.append(tk)

        elif tk.type == TokType.RPAREN:
            matched = False
            while stack:
                top = stack[-1]
                if top.type == TokType.LPAREN:
                    matched = True
                    stack.pop()
                    break
                out_rpn.append(stack.pop())
            if not matched:
                raise ParseError("mismatched parentheses")

    # pop remaining operators; any leftover paren -> mismatch
    while stack:
        top = stack[-1]
        if top.type in (TokType.LPAREN, TokType.RPAREN):
            raise ParseError("mismatched parentheses")
        out_rpn.append(stack.pop())

    return out_rpn
