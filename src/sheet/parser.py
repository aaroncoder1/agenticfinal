from __future__ import annotations

import re
from dataclasses import dataclass

from .tokenizer import Kind, Token, tokenize

_REF = re.compile(r"([A-Z]+)([0-9]+)")
_COMPARISONS = frozenset({"=", "<>", "<", ">", "<=", ">="})
_ADDITIVE = frozenset({"+", "-"})
_MULTIPLICATIVE = frozenset({"*", "/"})


def _split_ref(ref: str) -> tuple[int, int]:
    letters, digits = _REF.fullmatch(ref).groups()
    col = 0
    for ch in letters:
        col = col * 26 + ord(ch) - 64
    return col, int(digits)


def _join_ref(col: int, row: int) -> str:
    letters = ""
    while col:
        col, rem = divmod(col - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row}"


@dataclass(frozen=True)
class Number:
    value: float

    def cells(self) -> frozenset[str]:
        return frozenset()


@dataclass(frozen=True)
class Text:
    value: str

    def cells(self) -> frozenset[str]:
        return frozenset()


@dataclass(frozen=True)
class Cell:
    ref: str

    def cells(self) -> frozenset[str]:
        return frozenset({self.ref})


@dataclass(frozen=True)
class Range:
    start: str
    end: str

    def ordered_cells(self) -> list[str]:
        c1, r1 = _split_ref(self.start)
        c2, r2 = _split_ref(self.end)
        return [
            _join_ref(c, r)
            for r in range(min(r1, r2), max(r1, r2) + 1)
            for c in range(min(c1, c2), max(c1, c2) + 1)
        ]

    def cells(self) -> frozenset[str]:
        return frozenset(self.ordered_cells())


@dataclass(frozen=True)
class Negate:
    operand: Node

    def cells(self) -> frozenset[str]:
        return self.operand.cells()


@dataclass(frozen=True)
class BinOp:
    op: str
    left: Node
    right: Node

    def cells(self) -> frozenset[str]:
        return self.left.cells() | self.right.cells()


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Node, ...]

    def cells(self) -> frozenset[str]:
        return frozenset().union(*(arg.cells() for arg in self.args))


Node = Number | Text | Cell | Range | Negate | BinOp | Call


class ParseError(ValueError):
    def __init__(self, message: str, pos: int):
        super().__init__(message)
        self.pos = pos


def _describe(tok: Token) -> str:
    if tok.kind is Kind.NUMBER:
        return f"number {format(tok.value, '.15g')}"
    if tok.kind is Kind.TEXT:
        return f'text "{tok.value}"'
    if tok.kind is Kind.CELL:
        return f"cell {tok.value}"
    if tok.kind is Kind.FUNC:
        return f"function {tok.value}"
    return repr(tok.value)


class _Parser:
    def __init__(self, tokens: list[Token], end_pos: int):
        self.tokens = tokens
        self.end_pos = end_pos
        self.i = 0

    def peek(self) -> Token | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def advance(self) -> Token:
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def at(self, kind: Kind) -> bool:
        tok = self.peek()
        return tok is not None and tok.kind is kind

    def at_op(self, ops: frozenset[str]) -> bool:
        tok = self.peek()
        return tok is not None and tok.kind is Kind.OP and tok.value in ops

    def fail(self, expected: str) -> ParseError:
        tok = self.peek()
        pos = self.end_pos if tok is None else tok.pos
        found = "end of input" if tok is None else _describe(tok)
        return ParseError(f"Expected {expected} but found {found} at position {pos}", pos)

    def parse(self) -> Node:
        node = self.comparison()
        tok = self.peek()
        if tok is not None:
            raise ParseError(f"Unexpected {_describe(tok)} at position {tok.pos}", tok.pos)
        return node

    def comparison(self) -> Node:
        left = self.additive()
        while self.at_op(_COMPARISONS):
            op = self.advance().value
            left = BinOp(op, left, self.additive())
        return left

    def additive(self) -> Node:
        left = self.term()
        while self.at_op(_ADDITIVE):
            op = self.advance().value
            left = BinOp(op, left, self.term())
        return left

    def term(self) -> Node:
        left = self.unary()
        while self.at_op(_MULTIPLICATIVE):
            op = self.advance().value
            left = BinOp(op, left, self.unary())
        return left

    def unary(self) -> Node:
        if self.at_op(frozenset({"-"})):
            self.advance()
            return Negate(self.unary())
        return self.primary()

    def primary(self) -> Node:
        tok = self.peek()
        if tok is None:
            raise self.fail("a value")
        if tok.kind is Kind.NUMBER:
            self.advance()
            return Number(tok.value)
        if tok.kind is Kind.TEXT:
            self.advance()
            return Text(tok.value)
        if tok.kind is Kind.CELL:
            self.advance()
            if not self.at(Kind.COLON):
                return Cell(tok.value)
            self.advance()
            if not self.at(Kind.CELL):
                raise self.fail("a cell after ':'")
            return Range(tok.value, self.advance().value)
        if tok.kind is Kind.FUNC:
            return self.call()
        if tok.kind is Kind.LPAREN:
            self.advance()
            node = self.comparison()
            if not self.at(Kind.RPAREN):
                raise self.fail("')'")
            self.advance()
            return node
        raise self.fail("a value")

    def call(self) -> Node:
        name = self.advance().value
        if not self.at(Kind.LPAREN):
            raise self.fail(f"'(' after function name {name}")
        self.advance()
        args = [self.comparison()]
        while self.at(Kind.COMMA):
            self.advance()
            args.append(self.comparison())
        if not self.at(Kind.RPAREN):
            raise self.fail("',' or ')'")
        self.advance()
        return Call(name, tuple(args))


def parse(tokens: list[Token], end_pos: int) -> Node:
    return _Parser(tokens, end_pos).parse()


def parse_formula(text: str) -> Node:
    return parse(tokenize(text), len(text))
