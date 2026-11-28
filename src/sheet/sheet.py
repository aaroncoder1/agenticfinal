import re
from dataclasses import dataclass

from .evaluator import ERROR, REF, CellError, Value, evaluate
from .parser import Node, ParseError, parse_formula
from .tokenizer import TokenizeError

_CELL_NAME = re.compile(r"[A-Z]+[1-9][0-9]*")
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")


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
    def __init__(self) -> None:
        self._cells: dict[str, _Cell] = {}
        self._values: dict[str, Value] = {}

    def set(self, cell: str, text: str) -> None:
        name = _check_name(cell)
        if text == "":
            self._cells.pop(name, None)
            return
        formula = None
        if text.startswith("="):
            try:
                formula = parse_formula(text[1:])
            except (TokenizeError, ParseError):
                formula = ERROR
        self._cells[name] = _Cell(text, formula)

    def recalculate(self) -> None:
        values: dict[str, Value] = {}
        stack: list[str] = []

        def lookup(ref: str) -> Value:
            if not _CELL_NAME.fullmatch(ref):
                return REF
            if ref in values:
                return values[ref]
            cell = self._cells.get(ref)
            if cell is None:
                return None
            if cell.formula is None:
                value = _literal(cell.text)
            elif isinstance(cell.formula, CellError):
                value = cell.formula
            else:
                if ref in stack:
                    path = " -> ".join(stack[stack.index(ref) :] + [ref])
                    raise CircularReferenceError(f"Circular reference: {path}")
                stack.append(ref)
                try:
                    value = evaluate(cell.formula, lookup)
                finally:
                    stack.pop()
            values[ref] = value
            return value

        for ref in self._cells:
            lookup(ref)
        self._values = values

    def get_display(self, cell: str) -> str:
        return _format(self._values.get(_check_name(cell)))
