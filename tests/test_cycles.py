import pytest

from sheet import Sheet

MODES = ["incremental", "full"]


def make(mode, **cells):
    sheet = Sheet(mode=mode)
    for name, text in cells.items():
        sheet.set(name, text)
    sheet.recalculate()
    return sheet


def shown(sheet, *names):
    return [sheet.get_display(n) for n in names]


@pytest.mark.parametrize("mode", MODES)
def test_self_reference(mode):
    sheet = make(mode, A1="=A1", B1="=A1+1", C1="=5")
    assert shown(sheet, "A1", "B1", "C1") == ["#CYCLE", "#CYCLE", "5"]


@pytest.mark.parametrize("mode", MODES)
def test_two_cell_loop(mode):
    sheet = make(mode, A1="=B1+1", B1="=A1+1")
    assert shown(sheet, "A1", "B1") == ["#CYCLE", "#CYCLE"]


@pytest.mark.parametrize("mode", MODES)
def test_loop_through_a_range(mode):
    # A1 sums B1:B3, and B3 reads A1: A1 and B3 loop; B1 and B2 do not.
    sheet = make(mode, A1="=SUM(B1:B3)", B1="5", B2="6", B3="=A1+1", C1="=B1+B2")
    assert shown(sheet, "A1", "B3") == ["#CYCLE", "#CYCLE"]
    assert shown(sheet, "B1", "B2", "C1") == ["5", "6", "11"]


@pytest.mark.parametrize("mode", MODES)
def test_cells_next_to_a_loop_stay_normal(mode):
    sheet = make(
        mode,
        A1="=B1",
        B1="=A1",
        A2="3",
        B2="=A2*2",
        C2="=A2+B2",
        D2="=SUM(A2:C2)",
        C1="=IF(A2>1,10,20)",
    )
    assert shown(sheet, "A1", "B1") == ["#CYCLE", "#CYCLE"]
    assert shown(sheet, "A2", "B2", "C2", "D2", "C1") == ["3", "6", "9", "18", "10"]


@pytest.mark.parametrize("mode", MODES)
def test_dependents_of_a_loop_are_cycle_at_every_depth(mode):
    sheet = make(
        mode, A1="=B1", B1="=A1", C1="=A1+1", D1="=C1*2", E1="=SUM(C1:D1)", F1="=7"
    )
    assert shown(sheet, "C1", "D1", "E1") == ["#CYCLE"] * 3
    assert sheet.get_display("F1") == "7"


@pytest.mark.parametrize("mode", MODES)
def test_creating_a_loop_marks_cells_without_raising(mode):
    sheet = make(mode, A1="1", B1="=A1+1", C1="=B1+1", D1="7", E1="=C1+D1")
    assert shown(sheet, "A1", "B1", "C1", "E1") == ["1", "2", "3", "10"]

    sheet.set("A1", "=C1")  # A1 -> C1 -> B1 -> A1
    sheet.recalculate()
    assert shown(sheet, "A1", "B1", "C1", "E1") == ["#CYCLE"] * 4
    assert sheet.get_display("D1") == "7"


@pytest.mark.parametrize("mode", MODES)
def test_breaking_a_loop_restores_values(mode):
    sheet = make(mode, A1="=C1", B1="=A1+1", C1="=B1+1", D1="7", E1="=C1+D1")
    assert shown(sheet, "A1", "B1", "C1", "E1") == ["#CYCLE"] * 4

    sheet.set("A1", "10")
    sheet.recalculate()
    assert shown(sheet, "A1", "B1", "C1", "D1", "E1") == ["10", "11", "12", "7", "19"]


@pytest.mark.parametrize("mode", MODES)
def test_clearing_a_loop_cell_restores_the_others(mode):
    sheet = make(mode, A1="=A1", B1="=A1+1", C1="=B1+1")
    sheet.clear("A1")
    sheet.recalculate()
    assert shown(sheet, "A1", "B1", "C1") == ["", "1", "2"]


@pytest.mark.parametrize("mode", MODES)
def test_loop_that_stays_a_loop_after_an_edit(mode):
    sheet = make(mode, A1="=B1", B1="=A1", C1="=B1+1")
    sheet.set("A1", "=B1+100")
    sheet.recalculate()
    assert shown(sheet, "A1", "B1", "C1") == ["#CYCLE"] * 3


@pytest.mark.parametrize("mode", MODES)
def test_breaking_one_of_two_loops_leaves_the_other(mode):
    sheet = make(
        mode, A1="=B1", B1="=A1", C1="=D1", D1="=C1", E1="=A1", F1="=C1"
    )
    sheet.set("B1", "4")
    sheet.recalculate()
    assert shown(sheet, "A1", "B1", "E1") == ["4", "4", "4"]
    assert shown(sheet, "C1", "D1", "F1") == ["#CYCLE"] * 3


@pytest.mark.parametrize("mode", MODES)
def test_new_formula_reading_a_loop_cell_is_cycle(mode):
    sheet = make(mode, A1="=B1", B1="=A1")
    sheet.set("C1", "=A1+1")
    sheet.set("D1", "=SUM(A1:B1)")
    sheet.recalculate()
    assert shown(sheet, "C1", "D1") == ["#CYCLE", "#CYCLE"]


@pytest.mark.parametrize("mode", MODES)
def test_untaken_if_branch_still_counts_as_depending_on_the_loop(mode):
    sheet = make(mode, A1="=B1", B1="=A1")
    sheet.set("C1", "=IF(1>0,5,A1)")
    sheet.recalculate()
    assert sheet.get_display("C1") == "#CYCLE"


# Known limitation: Google Sheets returns 5 here, because IF never evaluates the
# untaken branch, so B1 never actually reads the loop. We show #CYCLE because
# dependencies are static, taken from the formula text (parser cells()), and
# every branch of an IF counts. Matching Sheets would need dependencies that
# depend on values. strict=True makes this fail loudly if the behavior changes.
@pytest.mark.xfail(strict=True, reason="dependencies are static, from formula text")
@pytest.mark.parametrize("mode", MODES)
def test_sheets_ignores_a_loop_in_the_untaken_if_branch(mode):
    sheet = make(mode, A1="=A1", B1="=IF(1>0,5,A1)")
    assert shown(sheet, "A1", "B1") == ["#CYCLE", "5"]


@pytest.mark.parametrize("mode", MODES)
def test_cell_depending_on_a_loop_recovers_when_it_stops_reading_it(mode):
    sheet = make(mode, A1="=B1", B1="=A1", C1="=A1+1")
    sheet.set("C1", "=5")
    sheet.recalculate()
    assert sheet.get_display("C1") == "5"
    assert shown(sheet, "A1", "B1") == ["#CYCLE", "#CYCLE"]


@pytest.mark.parametrize("mode", MODES)
def test_cycle_does_not_stop_later_edits_from_working(mode):
    sheet = make(mode, A1="=B1", B1="=A1", C1="1", D1="=C1+1")
    sheet.set("C1", "50")
    sheet.recalculate()
    assert sheet.get_display("D1") == "51"
    assert shown(sheet, "A1", "B1") == ["#CYCLE", "#CYCLE"]


def test_unrelated_edit_does_not_touch_an_existing_loop():
    sheet = make("incremental", A1="=B1", B1="=A1", C1="1", D1="=C1+1")
    sheet.set("C1", "2")
    sheet.recalculate()
    assert sheet.last_recalc_count == 2  # C1 and D1; the loop is left alone
    assert shown(sheet, "A1", "B1", "D1") == ["#CYCLE", "#CYCLE", "3"]


def test_incremental_count_includes_the_cells_marked_cycle():
    sheet = make("incremental", A1="1", B1="=A1+1", C1="=B1+1", D1="9")
    sheet.set("A1", "=C1")
    sheet.recalculate()
    assert sheet.last_recalc_count == 3  # A1, B1, C1; D1 is untouched
