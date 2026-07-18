"""
Token types and data structures.
Ported from my_bc.h (t_toktype, t_assoc, t_token).
"""
from dataclasses import dataclass
from enum import Enum, auto


class TokType(Enum):
    NUM = auto()     # numeric literal (int or float)
    OP = auto()      # + - * / % ~ (unary minus) ` (unary plus)
    LPAREN = auto()  # (
    RPAREN = auto()  # )


class Assoc(Enum):
    LEFT = auto()
    RIGHT = auto()


@dataclass
class Token:
    type: TokType
    value: float = 0     # valid when type == TokType.NUM (int or float)
    op: str = ""         # operator char, valid when type == TokType.OP
    prec: int = 0         # precedence
    assoc: Assoc = Assoc.LEFT

    def __repr__(self):
        if self.type == TokType.NUM:
            return f"NUM({self.value})"
        if self.type == TokType.OP:
            return f"OP({self.op})"
        if self.type == TokType.LPAREN:
            return "LPAREN"
        return "RPAREN"
