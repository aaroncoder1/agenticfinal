import re
from dataclasses import dataclass, field
from enum import Enum, auto

FUNCTIONS = frozenset({"SUM", "AVERAGE", "MIN", "MAX", "COUNT", "IF"})


class Kind(Enum):
    NUMBER = auto()
    CELL = auto()
    FUNC = auto()
    OP = auto()
    LPAREN = auto()
    RPAREN = auto()
    COMMA = auto()
    COLON = auto()
    TEXT = auto()


@dataclass(frozen=True)
class Token:
    kind: Kind
    value: str | float
    pos: int = field(default=0, compare=False)


class TokenizeError(ValueError):
    def __init__(self, message: str, pos: int):
        super().__init__(message)
        self.pos = pos


_TOKEN = re.compile(
    r"""
    (?P<space>\s+)
  | (?P<number>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<word>[A-Za-z][A-Za-z0-9_]*)
  | (?P<text>"(?:[^"]|"")*")
  | (?P<op><>|<=|>=|[-+*/=<>])
  | (?P<punct>[(),:])
    """,
    re.VERBOSE,
)
_CELL = re.compile(r"[A-Za-z]+[0-9]+")
_PUNCT = {
    "(": Kind.LPAREN,
    ")": Kind.RPAREN,
    ",": Kind.COMMA,
    ":": Kind.COLON,
}


def _word_token(word: str, pos: int) -> Token:
    upper = word.upper()
    if _CELL.fullmatch(word):
        return Token(Kind.CELL, upper, pos)
    if upper in FUNCTIONS:
        return Token(Kind.FUNC, upper, pos)
    raise TokenizeError(f"Unknown name {word!r} at position {pos}", pos)


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            if text[pos] == '"':
                raise TokenizeError(f"Unterminated text starting at position {pos}", pos)
            raise TokenizeError(f"Unexpected character {text[pos]!r} at position {pos}", pos)
        raw = m.group()
        group = m.lastgroup
        if group == "number":
            tokens.append(Token(Kind.NUMBER, float(raw), pos))
        elif group == "word":
            tokens.append(_word_token(raw, pos))
        elif group == "text":
            tokens.append(Token(Kind.TEXT, raw[1:-1].replace('""', '"'), pos))
        elif group == "op":
            tokens.append(Token(Kind.OP, raw, pos))
        elif group == "punct":
            tokens.append(Token(_PUNCT[raw], raw, pos))
        pos = m.end()
    return tokens
