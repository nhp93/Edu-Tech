"""
Test suite for the tokenizer -> shunting-yard -> evaluator engine.

Run with:
    cd calculator-service
    pytest
"""
import pytest

from src.lexer import lex
from src.shunting import to_rpn
from src.evaluator import evaluate
from include.errors import ParseError


def run(expr: str):
    return evaluate(to_rpn(lex(expr)))


@pytest.mark.parametrize("expr,expected", [
    ("3 + 4", 7),
    ("3 + 4 * 2", 11),          # precedence: * before +
    ("(3 + 4) * 2", 14),        # parentheses override precedence
    ("2 * 3 + 4 * 5", 26),
    ("10 - 2 - 3", 5),          # left-associativity of -
    ("2 * (3 + (4 - 1))", 12),  # nested parens
])
def test_precedence_and_grouping(expr, expected):
    assert run(expr) == expected


@pytest.mark.parametrize("expr,expected", [
    ("-5 + 3", -2),
    ("-(3 + 2)", -5),
    ("-3 * -2", 6),
    ("+5", 5),
    ("--5", 5),   # double negative
])
def test_unary_operators(expr, expected):
    assert run(expr) == expected


@pytest.mark.parametrize("expr,expected", [
    ("2^3", 8),
    ("2^3^2", 512),        # right-associative: 2^(3^2)
    ("-3^2", -9),          # exponent binds tighter than unary minus
    ("(-3)^2", 9),
    ("3 + 2^3", 11),       # exponent before addition
    ("2^2 + 3 * 2", 10),
    ("(4 + 3)^2 - 8", 41),
    ("5^2 - 3^2", 16),
])
def test_exponent_operator(expr, expected):
    assert run(expr) == expected


@pytest.mark.parametrize("expr", [
    "2^500",        # exponent too large
    "(-8)^0.5",     # negative base, fractional power -> not real
])
def test_exponent_guards_raise(expr):
    with pytest.raises(ParseError):
        run(expr)


@pytest.mark.parametrize("expr,expected", [
    ("10 % 3", 1),
    ("7 / 2", 3),        # int/int truncates
    ("-7 / 2", -3),      # truncation toward zero, not floor
    ("7.0 / 2", 3.5),    # float division is exact
    ("3.5 + 2.5", 6.0),
    (".5 + .5", 1.0),    # leading-decimal literal
    ("10.5 % 3", 1.5),
])
def test_numeric_semantics(expr, expected):
    assert run(expr) == expected


@pytest.mark.parametrize("expr", [
    "10 / 0",
    "10 % 0",
])
def test_division_by_zero_raises(expr):
    with pytest.raises(ParseError):
        run(expr)


@pytest.mark.parametrize("expr", [
    "(2 + 3",       # unmatched open paren
    "2 + 3)",       # unmatched close paren
    "2 3 4",        # malformed: leftover values
    "* 3",          # operator can't start (non-unary context)
    "2 + ",         # trailing operator
    "2 @ 3",        # unknown character
])
def test_invalid_expressions_raise(expr):
    with pytest.raises(ParseError):
        run(expr)


def test_rpn_steps_shape():
    """Sanity check that the RPN conversion used by the API's rpn_steps
    field produces the expected token sequence."""
    rpn = to_rpn(lex("3 + 4 * 2"))
    values = [t.value if t.type.name == "NUM" else t.op for t in rpn]
    assert values == [3, 4, 2, "*", "+"]
