from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass

from .evaluator import CYCLE, ERROR, REF, CellError, Value, evaluate
from .parser import Node, ParseError, parse_formula
from .tokenizer import TokenizeError

MODES = ("incremental", "full")

_CELL_NAME = re.compile(r"[A-Z]+[1-9][0-9]*")
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")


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
        self._last_recalculated: frozenset[str] = frozenset()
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

    def get_text(self, cell: str) -> str:
        stored = self._cells.get(_check_name(cell))
        return stored.text if stored else ""

    def cells(self) -> frozenset[str]:
        return frozenset(self._cells)

    @property
    def last_recalculated(self) -> frozenset[str]:
        return self._last_recalculated

    def is_error(self, cell: str) -> bool:
        return isinstance(self._values.get(_check_name(cell)), CellError)

    def dependencies_of(self, cell: str) -> frozenset[str]:
        return frozenset(self._deps.get(_check_name(cell), ()))

    def dependents_of(self, cell: str) -> frozenset[str]:
        return frozenset(self._dependents.get(_check_name(cell), ()))

    def recalculate(self) -> None:
        full = self.mode == "full"
        affected = set(self._cells) if full else self._downstream(self._dirty)
        base = {} if full else self._values
        poisoned = set() if full else self._poisoned(affected, base)
        order = self._topological_order(affected - poisoned)
        computed: dict[str, Value] = dict.fromkeys(affected.difference(order), CYCLE)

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
        self.last_recalc_count = len(affected)
        self._last_recalculated = frozenset(affected)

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

    def _poisoned(self, affected: set[str], base: dict[str, Value]) -> set[str]:
        # Affected cells that read an unaffected cell already marked #CYCLE,
        # plus everything affected downstream of them.
        poisoned = {
            ref
            for ref in affected
            if any(dep not in affected and base.get(dep) == CYCLE for dep in self._deps.get(ref, ()))
        }
        pending = list(poisoned)
        while pending:
            ref = pending.pop()
            for user in self._dependents.get(ref, ()):
                if user in affected and user not in poisoned:
                    poisoned.add(user)
                    pending.append(user)
        return poisoned

    def _topological_order(self, cells: set[str]) -> list[str]:
        # Cells in a loop, or downstream of one, never become ready and are
        # left out of the returned order.
        waiting = {
            ref: sum(1 for dep in self._deps.get(ref, ()) if dep in cells)
            for ref in cells
        }
        ready = deque(ref for ref, count in waiting.items() if count == 0)
        order: list[str] = []
        while ready:
            ref = ready.popleft()
            order.append(ref)
            for user in self._dependents.get(ref, ()):
                if user in cells:
                    waiting[user] -= 1
                    if waiting[user] == 0:
                        ready.append(user)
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
