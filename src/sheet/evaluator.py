from __future__ import annotations

import operator
from collections.abc import Callable
from dataclasses import dataclass

from .parser import BinOp, Call, Cell, Negate, Node, Number, Range, Text


@dataclass(frozen=True)
class CellError:
    code: str

    def __str__(self) -> str:
        return self.code


DIV0 = CellError("#DIV/0!")
REF = CellError("#REF!")
CYCLE = CellError("#CYCLE")
VALUE = CellError("#VALUE!")
NA = CellError("#N/A")
ERROR = CellError("#ERROR!")

Value = float | str | bool | CellError | None
Lookup = Callable[[str], Value]

_COMPARISONS = {
    "=": operator.eq,
    "<>": operator.ne,
    "<": operator.lt,
    ">": operator.gt,
    "<=": operator.le,
    ">=": operator.ge,
}
_AGGREGATES = frozenset({"SUM", "AVERAGE", "MIN", "MAX", "COUNT"})


def _is_number(value: Value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _to_number(value: Value) -> float | CellError:
    if value is None:
        return 0.0
    if isinstance(value, (bool, int, float)):
        return float(value)
    return VALUE


def _to_bool(value: Value) -> bool | CellError:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return VALUE


def _sort_key(value: Value) -> tuple[int, object]:
    if isinstance(value, bool):
        return (2, value)
    if isinstance(value, str):
        return (1, value.lower())
    return (0, value)


def _fill_blank(value: Value, other: Value) -> Value:
    if value is not None:
        return value
    if isinstance(other, bool):
        return False
    if isinstance(other, str):
        return ""
    return 0.0


def _compare(op: str, left: Value, right: Value) -> bool:
    a = _fill_blank(left, right)
    b = _fill_blank(right, left)
    return _COMPARISONS[op](_sort_key(a), _sort_key(b))


def _binop(node: BinOp, lookup: Lookup) -> Value:
    left = evaluate(node.left, lookup)
    right = evaluate(node.right, lookup)
    if isinstance(left, CellError):
        return left
    if isinstance(right, CellError):
        return right
    if node.op in _COMPARISONS:
        return _compare(node.op, left, right)
    a = _to_number(left)
    b = _to_number(right)
    if isinstance(a, CellError):
        return a
    if isinstance(b, CellError):
        return b
    if node.op == "+":
        result = a + b
    elif node.op == "-":
        result = a - b
    elif node.op == "*":
        result = a * b
    else:
        if b == 0:
            return DIV0
        result = a / b
    return result + 0.0  # turns -0.0 into 0.0


def _if(args: tuple[Node, ...], lookup: Lookup) -> Value:
    if len(args) not in (2, 3):
        return NA
    condition = evaluate(args[0], lookup)
    if isinstance(condition, CellError):
        return condition
    truth = _to_bool(condition)
    if isinstance(truth, CellError):
        return truth
    if truth:
        return evaluate(args[1], lookup)
    return evaluate(args[2], lookup) if len(args) == 3 else False


def _collect_numbers(
    args: tuple[Node, ...], lookup: Lookup, count_mode: bool
) -> list[float] | CellError:
    numbers: list[float] = []
    for arg in args:
        if isinstance(arg, (Range, Cell)):
            refs = arg.ordered_cells() if isinstance(arg, Range) else [arg.ref]
            for ref in refs:
                value = lookup(ref)
                if isinstance(value, CellError):
                    if count_mode:
                        continue
                    return value
                if _is_number(value):
                    numbers.append(float(value))
            continue
        value = evaluate(arg, lookup)
        if count_mode and isinstance(value, (CellError, str)):
            continue
        if isinstance(value, CellError):
            return value
        if isinstance(value, str):
            return VALUE
        if value is not None:
            numbers.append(_to_number(value))
    return numbers


def _aggregate(name: str, args: tuple[Node, ...], lookup: Lookup) -> Value:
    if not args:
        return NA
    numbers = _collect_numbers(args, lookup, count_mode=name == "COUNT")
    if isinstance(numbers, CellError):
        return numbers
    if name == "COUNT":
        return float(len(numbers))
    if name == "SUM":
        return float(sum(numbers))
    if name == "AVERAGE":
        return sum(numbers) / len(numbers) if numbers else DIV0
    if name == "MIN":
        return min(numbers, default=0.0)
    return max(numbers, default=0.0)


def _call(node: Call, lookup: Lookup) -> Value:
    if node.name == "IF":
        return _if(node.args, lookup)
    if node.name in _AGGREGATES:
        return _aggregate(node.name, node.args, lookup)
    raise ValueError(f"Unknown function {node.name!r}")


def evaluate(node: Node, lookup: Lookup) -> Value:
    if isinstance(node, Number):
        return node.value
    if isinstance(node, Text):
        return node.value
    if isinstance(node, Cell):
        return lookup(node.ref)
    if isinstance(node, Range):
        return VALUE
    if isinstance(node, Negate):
        value = evaluate(node.operand, lookup)
        if isinstance(value, CellError):
            return value
        number = _to_number(value)
        return number if isinstance(number, CellError) else 0.0 - number
    if isinstance(node, BinOp):
        return _binop(node, lookup)
    if isinstance(node, Call):
        return _call(node, lookup)
    raise TypeError(f"Unknown node {node!r}")
