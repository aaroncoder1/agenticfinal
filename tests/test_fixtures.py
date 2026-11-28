import csv
import math
import re
from pathlib import Path

import pytest

from sheet import Sheet

FIXTURES = Path(__file__).parent / "fixtures"
NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")
REL_TOL = 1e-6
ABS_TOL = 1e-9

SCENARIOS = sorted(p.name for p in FIXTURES.iterdir() if (p / "input.csv").is_file())


def read_grid(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def cell_name(row, col):
    n = col + 1
    letters = ""
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row + 1}"


def matches(expected, actual):
    if NUMBER.fullmatch(expected) and NUMBER.fullmatch(actual):
        return math.isclose(
            float(expected), float(actual), rel_tol=REL_TOL, abs_tol=ABS_TOL
        )
    return expected == actual


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_fixture(scenario):
    folder = FIXTURES / scenario
    inputs = read_grid(folder / "input.csv")

    expected_path = folder / "expected.csv"
    if not expected_path.is_file():
        pytest.fail(f"{scenario}: expected.csv is missing")
    expected = read_grid(expected_path)

    in_shape = (len(inputs), {len(row) for row in inputs})
    ex_shape = (len(expected), {len(row) for row in expected})
    assert in_shape == ex_shape, (
        f"{scenario}: input.csv shape {in_shape} != expected.csv shape {ex_shape}"
    )

    sheet = Sheet()
    for r, row in enumerate(inputs):
        for c, text in enumerate(row):
            sheet.set(cell_name(r, c), text)
    sheet.recalculate()

    mismatches = []
    for r, row in enumerate(expected):
        for c, want in enumerate(row):
            name = cell_name(r, c)
            got = sheet.get_display(name)
            if not matches(want, got):
                mismatches.append(
                    f"{name}: input={inputs[r][c]!r} expected={want!r} got={got!r}"
                )
    assert not mismatches, f"{scenario}: {len(mismatches)} cell(s) differ\n" + "\n".join(
        mismatches
    )
