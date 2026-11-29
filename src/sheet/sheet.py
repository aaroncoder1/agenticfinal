from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass

from .evaluator import ERROR, REF, CellError, Value, evaluate
from .parser import Node, ParseError, parse_formula
from .tokenizer import TokenizeError

MODES = ("incremental", "full")

_CELL_NAME = re.compile(r"[A-Z]+[1-9][0-9]*")
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")
_MAX_NAMES_SHOWN = 10


class CircularReferenceError(Exception):
    pass


@dataclass
class _Cell:
    text: str
    formula: Node | CellError | None


def _check_name(cell: str) -> str:
    name = cell.upper()
    if not _CELL_NAME.fullmatch(name):
        raise ValueError(f"Invalid cell name {cell!r}")
    return name


def _literal(text: str) -> Value:
    return float(text) if _NUMBER.fullmatch(text) else text


def _format(value: Value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value)


class Sheet:
    def __init__(self, mode: str = "incremental") -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {MODES}")
        self.mode = mode
        self.last_recalc_count = 0
        self._cells: dict[str, _Cell] = {}
        self._values: dict[str, Value] = {}
        self._deps: dict[str, set[str]] = {}
        self._dependents: dict[str, set[str]] = {}
        self._dirty: set[str] = set()

    def set(self, cell: str, text: str) -> None:
        name = _check_name(cell)
        existing = self._cells.get(name)
        if (existing.text if existing else "") == text:
            return
        self._unlink(name)
        if text == "":
            del self._cells[name]
        else:
            formula = None
            if text.startswith("="):
                try:
                    formula = parse_formula(text[1:])
                except (TokenizeError, ParseError):
                    formula = ERROR
            self._cells[name] = _Cell(text, formula)
            self._link(name, formula)
        self._dirty.add(name)

    def clear(self, cell: str) -> None:
        self.set(cell, "")

    def dependencies_of(self, cell: str) -> frozenset[str]:
        return frozenset(self._deps.get(_check_name(cell), ()))

    def dependents_of(self, cell: str) -> frozenset[str]:
        return frozenset(self._dependents.get(_check_name(cell), ()))

    def recalculate(self) -> None:
        full = self.mode == "full"
        affected = set(self._cells) if full else self._downstream(self._dirty)
        order = self._topological_order(affected)
        base = {} if full else self._values
        computed: dict[str, Value] = {}

        def lookup(ref: str) -> Value:
            if not _CELL_NAME.fullmatch(ref):
                return REF
            if ref in computed:
                return computed[ref]
            return base.get(ref)

        for ref in order:
            computed[ref] = self._compute(ref, lookup)

        if full:
            self._values = {ref: v for ref, v in computed.items() if v is not None}
        else:
            for ref, value in computed.items():
                if value is None:
                    self._values.pop(ref, None)
                else:
                    self._values[ref] = value
        self._dirty.clear()
        self.last_recalc_count = len(order)

    def get_display(self, cell: str) -> str:
        return _format(self._values.get(_check_name(cell)))

    def _link(self, name: str, formula: Node | CellError | None) -> None:
        if formula is None or isinstance(formula, CellError):
            return
        deps = set(formula.cells())
        self._deps[name] = deps
        for dep in deps:
            self._dependents.setdefault(dep, set()).add(name)

    def _unlink(self, name: str) -> None:
        for dep in self._deps.pop(name, ()):
            users = self._dependents[dep]
            users.discard(name)
            if not users:
                del self._dependents[dep]

    def _downstream(self, edited: set[str]) -> set[str]:
        affected = set(edited)
        pending = list(edited)
        while pending:
            ref = pending.pop()
            for user in self._dependents.get(ref, ()):
                if user not in affected:
                    affected.add(user)
                    pending.append(user)
        return affected

    def _topological_order(self, affected: set[str]) -> list[str]:
        waiting = {
            ref: sum(1 for dep in self._deps.get(ref, ()) if dep in affected)
            for ref in affected
        }
        ready = deque(ref for ref, count in waiting.items() if count == 0)
        order: list[str] = []
        while ready:
            ref = ready.popleft()
            order.append(ref)
            for user in self._dependents.get(ref, ()):
                if user in affected:
                    waiting[user] -= 1
                    if waiting[user] == 0:
                        ready.append(user)
        if len(order) < len(affected):
            stuck = sorted(affected.difference(order))
            shown = ", ".join(stuck[:_MAX_NAMES_SHOWN])
            if len(stuck) > _MAX_NAMES_SHOWN:
                shown += f" and {len(stuck) - _MAX_NAMES_SHOWN} more"
            raise CircularReferenceError(f"Circular reference involving: {shown}")
        return order

    def _compute(self, ref: str, lookup) -> Value:
        cell = self._cells.get(ref)
        if cell is None:
            return None
        if cell.formula is None:
            return _literal(cell.text)
        if isinstance(cell.formula, CellError):
            return cell.formula
        return evaluate(cell.formula, lookup)
