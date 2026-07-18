"""
LEXER (string -> tokens)

Tasks:
    - parse numeric literals (int or decimal, e.g. 3, 3.5, 0.25)
    - recognize ops: + - * / % ( )
    - skip spaces
    - detect unary +/-:
        * beginning of input
        * after '('
        * after another operator

Unary internal representation:
    '`' => unary plus
    '~' => unary minus
"""
from include.tokens import Token, TokType, Assoc
from include.errors import ParseError


def _push_num(out_tokens: list, v: float) -> None:
    out_tokens.append(Token(type=TokType.NUM, value=v))


def _push_paren(out_tokens: list, left: bool) -> None:
    out_tokens.append(Token(type=TokType.LPAREN if left else TokType.RPAREN))


def _push_op(out_tokens: list, op: str, unary: bool) -> None:
    if unary:
        # map to synthetic unary op symbols, high precedence, right-assoc
        if op == "-":
            mapped = "~"  # unary -
        elif op == "+":
            mapped = "`"  # unary +
        else:
            raise ParseError(f"invalid unary operator: {op}")
        out_tokens.append(Token(type=TokType.OP, op=mapped, prec=3, assoc=Assoc.RIGHT))
    elif op == "^":
        # exponent: binds tighter than * / %, and is right-associative so
        # 2^3^2 == 2^(3^2). Sits above unary too, so -3^2 == -(3^2).
        out_tokens.append(Token(type=TokType.OP, op="^", prec=4, assoc=Assoc.RIGHT))
    else:
        if op in ("*", "/", "%"):
            prec = 2
        else:  # + -
            prec = 1
        out_tokens.append(Token(type=TokType.OP, op=op, prec=prec, assoc=Assoc.LEFT))


def lex(s: str) -> list[Token]:
    """Convert an expression string into a list of Tokens.
    Raises ParseError on any invalid input."""
    tokens: list[Token] = []
    i = 0
    n = len(s)
    expect_unary = True

    while i < n:
        c = s[i]

        if c.isspace():
            i += 1
            continue

        if c.isdigit() or (c == "." and i + 1 < n and s[i + 1].isdigit()):
            start = i
            seen_dot = False
            while i < n and (s[i].isdigit() or (s[i] == "." and not seen_dot)):
                if s[i] == ".":
                    seen_dot = True
                i += 1
            literal = s[start:i]
            try:
                value = float(literal) if seen_dot else int(literal)
            except ValueError:
                raise ParseError(f"invalid numeric literal '{literal}'")
            _push_num(tokens, value)
            expect_unary = False  # after a num, following - or + is binary

        elif c in ("+", "-"):
            _push_op(tokens, c, expect_unary)
            i += 1
            expect_unary = True  # after any op, next could be unary

        elif c in ("*", "/", "%", "^"):
            if expect_unary:
                raise ParseError(f"unexpected operator '{c}'")
            _push_op(tokens, c, False)
            i += 1
            expect_unary = True

        elif c == "(":
            _push_paren(tokens, True)
            i += 1
            expect_unary = True

        elif c == ")":
            _push_paren(tokens, False)
            i += 1
            expect_unary = False

        else:
            raise ParseError(f"unexpected character '{c}'")

    return tokens
