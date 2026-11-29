import csv
import random
from pathlib import Path

import pytest

from sheet import Sheet
from sheet.parser import parse_formula

MODES = ["incremental", "full"]
GRADE_INPUT = Path(__file__).parent / "fixtures" / "grade_calculator" / "input.csv"


def make(mode="incremental", **cells):
    sheet = Sheet(mode=mode)
    for name, text in cells.items():
        sheet.set(name, text)
    sheet.recalculate()
    return sheet


# ---- dependency maps -------------------------------------------------------


def test_dependencies_and_dependents_follow_formulas():
    sheet = Sheet()
    sheet.set("B1", "=A1+SUM(C1:C3)")
    assert sheet.dependencies_of("B1") == {"A1", "C1", "C2", "C3"}
    assert sheet.dependents_of("A1") == {"B1"}
    assert sheet.dependents_of("C2") == {"B1"}
    assert sheet.dependents_of("B1") == frozenset()
    assert sheet.dependencies_of("A1") == frozenset()


def test_a_cell_can_have_several_dependents():
    sheet = Sheet()
    sheet.set("B1", "=A1")
    sheet.set("B2", "=A1*2")
    assert sheet.dependents_of("A1") == {"B1", "B2"}


def test_changing_a_formula_relinks_the_maps():
    sheet = Sheet()
    sheet.set("B1", "=A1")
    sheet.set("B1", "=D1")
    assert sheet.dependencies_of("B1") == {"D1"}
    assert sheet.dependents_of("A1") == frozenset()
    assert sheet.dependents_of("D1") == {"B1"}


def test_overwriting_a_formula_with_a_literal_unlinks_it():
    sheet = Sheet()
    sheet.set("B1", "=A1")
    sheet.set("B1", "5")
    assert sheet.dependencies_of("B1") == frozenset()
    assert sheet.dependents_of("A1") == frozenset()


def test_clear_unlinks_the_cell_and_set_empty_does_the_same():
    sheet = Sheet()
    sheet.set("B1", "=A1")
    sheet.set("B2", "=A1")
    sheet.clear("B1")
    assert sheet.dependencies_of("B1") == frozenset()
    assert sheet.dependents_of("A1") == {"B2"}
    sheet.set("B2", "")
    assert sheet.dependents_of("A1") == frozenset()


def test_clearing_a_cell_that_others_use_keeps_their_dependency():
    sheet = Sheet()
    sheet.set("A1", "5")
    sheet.set("B1", "=A1")
    sheet.clear("A1")
    assert sheet.dependents_of("A1") == {"B1"}


def test_unparseable_formula_has_no_dependencies():
    sheet = Sheet()
    sheet.set("B1", "=A1+")
    assert sheet.dependencies_of("B1") == frozenset()
    assert sheet.dependents_of("A1") == frozenset()


def test_self_reference_is_recorded():
    sheet = Sheet()
    sheet.set("A1", "=A1")
    assert sheet.dependencies_of("A1") == {"A1"}
    assert sheet.dependents_of("A1") == {"A1"}


# ---- recalculation counts --------------------------------------------------


def test_only_downstream_cells_are_recalculated():
    sheet = make(A1="1", B1="=A1+1", C1="=B1+1", D1="=5")
    assert sheet.last_recalc_count == 4

    sheet.set("A1", "10")
    sheet.recalculate()
    assert sheet.last_recalc_count == 3  # A1, B1, C1; D1 is untouched
    assert sheet.get_display("C1") == "12"

    sheet.set("C1", "=B1+100")
    sheet.recalculate()
    assert sheet.last_recalc_count == 1  # C1 has no dependents
    assert sheet.get_display("C1") == "111"


def test_unchanged_set_and_nothing_to_do_recalculate_zero_cells():
    sheet = make(A1="1", B1="=A1")
    sheet.set("A1", "1")
    sheet.set("Z9", "")
    sheet.recalculate()
    assert sheet.last_recalc_count == 0


def test_diamond_recalculates_each_cell_once():
    sheet = make(A1="1", B1="=A1", C1="=A1", D1="=B1+C1")
    sheet.set("A1", "4")
    sheet.recalculate()
    assert sheet.last_recalc_count == 4
    assert sheet.get_display("D1") == "8"


def test_several_edits_before_one_recalculate_share_the_work():
    sheet = make(A1="1", B1="=A1", C1="=B1", D1="=5", E1="=D1")
    sheet.set("A1", "2")
    sheet.set("D1", "6")
    sheet.recalculate()
    assert sheet.last_recalc_count == 5
    assert sheet.get_display("C1") == "2"
    assert sheet.get_display("E1") == "6"


def test_clearing_a_cell_recalculates_it_and_its_dependents():
    sheet = make(A1="5", B1="=A1+1", C1="=B1+1")
    sheet.clear("A1")
    sheet.recalculate()
    assert sheet.last_recalc_count == 3
    assert sheet.get_display("A1") == ""
    assert sheet.get_display("B1") == "1"
    assert sheet.get_display("C1") == "2"


def test_filling_a_blank_cell_updates_formulas_that_were_waiting_on_it():
    sheet = make(B1="=A1+1")
    assert sheet.get_display("B1") == "1"
    sheet.set("A1", "9")
    sheet.recalculate()
    assert sheet.last_recalc_count == 2
    assert sheet.get_display("B1") == "10"


def test_full_mode_recalculates_every_cell_each_time():
    sheet = make(mode="full", A1="1", B1="=A1+1", C1="=B1+1", D1="=5")
    sheet.set("A1", "10")
    sheet.recalculate()
    assert sheet.last_recalc_count == 4
    assert sheet.get_display("C1") == "12"


def test_full_mode_forgets_cleared_cells():
    sheet = make(mode="full", A1="5", B1="=A1+1")
    sheet.clear("A1")
    sheet.recalculate()
    assert sheet.get_display("A1") == ""
    assert sheet.get_display("B1") == "1"


# ---- incremental == full under random edits --------------------------------

COLS, ROWS = 6, 8


def cell_name(col, row):
    return f"{chr(65 + col)}{row + 1}"


def random_expr(rng, row, col, depth, free=False):
    # free=False: only earlier cells (row-major) are referenced, so no cycles.
    # free=True: any cell may be referenced, so loops are likely.
    limit = ROWS * COLS if free else row * COLS + col
    rows = ROWS if free else row

    def ref():
        i = rng.randrange(limit)
        return cell_name(i % COLS, i // COLS)

    def atom():
        if limit > 0 and rng.random() < 0.6:
            return ref()
        return str(rng.choice([0, 1, 2, 3, 7, 10, 2.5]))

    def rect():
        r1, r2 = sorted(rng.randrange(rows) for _ in range(2))
        c1, c2 = sorted(rng.randrange(COLS) for _ in range(2))
        return f"{cell_name(c1, r1)}:{cell_name(c2, r2)}"

    def aggregate(d):
        func = rng.choice(["SUM", "AVERAGE", "MIN", "MAX", "COUNT"])
        args = [
            rect() if rows > 0 and rng.random() < 0.5 else expr(d - 1)
            for _ in range(rng.randint(1, 3))
        ]
        return f"{func}({','.join(args)})"

    def expr(d):
        roll = rng.random()
        if d == 0 or roll < 0.25:
            return atom()
        if roll < 0.6:
            return f"({expr(d - 1)}{rng.choice('+-*/')}{expr(d - 1)})"
        if roll < 0.7:
            return f"-{expr(d - 1)}"
        if roll < 0.9:
            return aggregate(d)
        cmp = rng.choice(["<", ">", "=", "<>", "<=", ">="])
        return f"IF({expr(d - 1)}{cmp}{expr(d - 1)},{expr(d - 1)},{expr(d - 1)})"

    return expr(depth)


def random_content(rng, col, row, free=False):
    roll = rng.random()
    if roll < 0.15:
        return ""
    if roll < 0.35:
        return str(rng.choice([0, 1, 2, 3, 5, 8, 13, -4, 2.5]))
    if roll < 0.45:
        return rng.choice(["x", "hello", "Yes"])
    if free and rng.random() < 0.4:
        return str(rng.choice([1, 2, 3, 5]))
    return "=" + random_expr(rng, row, col, 3, free)


def expected_cycle_cells(texts):
    """Cells on a loop or reading one, by plain graph reachability."""
    deps = {
        name: parse_formula(text[1:]).cells()
        for name, text in texts.items()
        if text.startswith("=")
    }

    def reaches(start, target):
        seen, stack = set(), list(deps.get(start, ()))
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node not in seen:
                seen.add(node)
                stack.extend(deps.get(node, ()))
        return False

    on_loop = {name for name in deps if reaches(name, name)}
    return {name for name in deps if name in on_loop or any(reaches(name, c) for c in on_loop)}


def run_random_edits(seed, free):
    rng = random.Random(seed)
    names = [cell_name(c, r) for r in range(ROWS) for c in range(COLS)]
    texts = {}
    sheet = Sheet(mode="incremental")
    cycle_cells_seen = 0

    def edit():
        col, row = rng.randrange(COLS), rng.randrange(ROWS)
        text = random_content(rng, col, row, free)
        texts[cell_name(col, row)] = text
        sheet.set(cell_name(col, row), text)

    def assert_correct():
        nonlocal cycle_cells_seen
        oracle = Sheet(mode="full")
        for name, text in texts.items():
            oracle.set(name, text)
        oracle.recalculate()
        cycles = expected_cycle_cells(texts)
        cycle_cells_seen += len(cycles)
        for name in names:
            assert sheet.get_display(name) == oracle.get_display(name), (
                f"{name}: {texts.get(name)!r}"
            )
            assert (sheet.get_display(name) == "#CYCLE") == (name in cycles), (
                f"{name}: {texts.get(name)!r}"
            )

    for _ in range(COLS * ROWS * 2):
        edit()
    sheet.recalculate()
    assert_correct()

    for _ in range(150):
        for _ in range(rng.randint(1, 3)):
            edit()
        sheet.recalculate()
        assert sheet.last_recalc_count <= COLS * ROWS
        assert_correct()
    return cycle_cells_seen


@pytest.mark.parametrize("seed", range(8))
def test_incremental_matches_full_after_random_edits(seed):
    assert run_random_edits(seed, free=False) == 0


@pytest.mark.parametrize("seed", range(8))
def test_incremental_matches_full_and_graph_oracle_with_random_loops(seed):
    assert run_random_edits(seed, free=True) > 0


# ---- long chain ------------------------------------------------------------

CHAIN = 10_000


@pytest.mark.parametrize("mode", MODES)
def test_ten_thousand_cell_chain(mode):
    sheet = Sheet(mode=mode)
    sheet.set("A1", "1")
    for i in range(2, CHAIN + 1):
        sheet.set(f"A{i}", f"=A{i - 1}+1")
    sheet.recalculate()
    assert sheet.get_display(f"A{CHAIN}") == "10000"
    assert sheet.last_recalc_count == CHAIN

    # A1 = 5 makes A_k = k + 4, so A10000 = 10004; every cell is downstream.
    sheet.set("A1", "5")
    sheet.recalculate()
    assert sheet.get_display(f"A{CHAIN}") == "10004"
    assert sheet.last_recalc_count == CHAIN

    # A9989 = 9993, so A9990 = 10093 and A10000 = 10093 + 10 = 10103.
    # Only A9990..A10000 are downstream of the edit: 11 cells.
    sheet.set("A9990", "=A9989+100")
    sheet.recalculate()
    assert sheet.get_display(f"A{CHAIN}") == "10103"
    assert sheet.last_recalc_count == (11 if mode == "incremental" else CHAIN)


def test_chain_built_in_reverse_order_resolves():
    sheet = Sheet()
    for i in range(CHAIN, 1, -1):
        sheet.set(f"A{i}", f"=A{i - 1}+1")
    sheet.set("A1", "1")
    sheet.recalculate()
    assert sheet.get_display(f"A{CHAIN}") == "10000"


# ---- grade calculator ------------------------------------------------------


def load_grades(mode):
    sheet = Sheet(mode=mode)
    with open(GRADE_INPUT, newline="", encoding="utf-8") as f:
        for r, row in enumerate(csv.reader(f)):
            for c, text in enumerate(row):
                sheet.set(cell_name(c, r), text)
    sheet.recalculate()
    return sheet


def all_displays(sheet):
    return {cell_name(c, r): sheet.get_display(cell_name(c, r)) for r in range(14) for c in range(12)}


def test_editing_one_grade_recalculates_only_its_dependents():
    sheet = load_grades("incremental")
    # 12 headers + 6 in the weight row (label, G2:J2, K2)
    # + 83 in student rows (7 x 12 minus Dan's blank HW3)
    # + 10 in the stats rows (5 rows x label and K).
    assert sheet.last_recalc_count == 111

    before = all_displays(sheet)

    # Alice's HW1 (B3) 95 -> 0. Cells downstream of B3:
    #   B3 itself
    #   I3 (HW Avg = AVERAGE(B3:D3))
    #   K3 (Total uses I3) and L3 (Letter uses K3)
    #   K10, K11, K12, K13 (AVERAGE/MAX/MIN/COUNT over K3:K9, all use K3)
    #   K14 (Curve needed? uses K10)
    # = 1 + 1 + 2 + 4 + 1 = 9 cells.
    sheet.set("B3", "0")
    sheet.recalculate()
    assert sheet.last_recalc_count == 9

    assert float(sheet.get_display("I3")) == pytest.approx(190 / 3)
    # (190/3)*0.2 + 95*0.2 + 92*0.25 + 94*0.35 = 12.6667 + 19 + 23 + 32.9
    assert float(sheet.get_display("K3")) == pytest.approx(87.5666667)
    assert sheet.get_display("L3") == "B"

    touched = {"B3", "I3", "K3", "L3", "K10", "K11", "K12", "K13", "K14"}
    after = all_displays(sheet)
    assert {n for n in before if n not in touched and before[n] != after[n]} == set()

    full = load_grades("full")
    full.set("B3", "0")
    full.recalculate()
    assert all_displays(full) == after
    assert full.last_recalc_count == 111

    # The midterm weight (G2) feeds the total of every student. Downstream:
    #   G2 itself
    #   K2 (weight check = G2+H2+I2+J2)
    #   K3..K9 (7 totals) and L3..L9 (7 letters)
    #   K10, K11, K12, K13 (stats over K3:K9) and K14 (uses K10)
    # = 1 + 1 + 7 + 7 + 4 + 1 = 21 cells.
    sheet.set("G2", "0.3")
    sheet.recalculate()
    assert sheet.last_recalc_count == 21
    full.set("G2", "0.3")
    full.recalculate()
    assert all_displays(full) == all_displays(sheet)

    # L3 is a leaf: nothing depends on it, so replacing it recalculates 1 cell.
    sheet.set("L3", "x")
    sheet.recalculate()
    assert sheet.last_recalc_count == 1
