"""
Error handling. Ported from error.c.

In C this was a global error flag + message. In Python, an exception is the
natural equivalent, so lexer/parser/evaluator now raise ParseError instead of
returning error codes. This is idiomatic Python and also fixes a bug from the
original: main.c never actually checked lex()/to_rpn()'s return values or
called err_print_and_clear(), so parse errors were silently swallowed.
"""


class ParseError(Exception):
    """Raised on lexing, parsing, or evaluation errors."""
    pass
