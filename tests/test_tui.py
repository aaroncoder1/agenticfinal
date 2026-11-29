import asyncio
import csv
import shutil
from pathlib import Path

import pytest
from textual.coordinate import Coordinate
from textual.widgets import DataTable, Input, Label, Static

from sheet.files import col_index, load_csv
from sheet.tui import FLASH_STYLE, SheetApp

FIXTURES = Path(__file__).parent / "fixtures"


def copy_fixture(tmp_path, name):
    target = tmp_path / f"{name}.csv"
    shutil.copy(FIXTURES / name / "input.csv", target)
    return target


@pytest.fixture
def grades(tmp_path):
    return copy_fixture(tmp_path, "grade_calculator")


async def goto(pilot, name):
    """Move from A1 to a cell with arrow keys, like a user would."""
    letters = name.rstrip("0123456789")
    row = int(name[len(letters):])
    await pilot.press(*(["down"] * (row - 1) + ["right"] * col_index(letters)))
    await pilot.pause()


async def type_over(pilot, text):
    """Enter edit mode on the selected cell and replace its contents."""
    await pilot.press("enter", "end")
    box = pilot.app.query_one("#formula", Input)
    await pilot.press(*(["backspace"] * len(box.value)))
    if text:
        await pilot.press(*text)
    await pilot.press("enter")
    await pilot.pause()


def status(app):
    return app.query_one("#status", Static).content


def shown(app, row, col):
    return app.query_one(DataTable).get_cell_at(Coordinate(row, col))


def run(scenario):
    asyncio.run(scenario())


def test_grid_has_letters_numbers_and_computed_values(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            grid = app.query_one(DataTable)
            assert [str(c.label) for c in grid.columns.values()][:3] == ["A", "B", "C"]
            assert [str(r.label) for r in grid.rows.values()][:3] == ["1", "2", "3"]
            assert shown(app, 2, 0).plain == "Alice"
            assert shown(app, 2, 10).plain == "93.9"  # K3, a computed total
            assert shown(app, 2, 11).plain == "A"  # L3, a letter grade
            assert status(app) == (
                "Loaded grade_calculator.csv: 111 cells (20 rows x 14 columns shown)"
            )

    run(scenario)


def test_arrow_keys_move_and_formula_bar_shows_raw_text(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            assert app.selected == "A1"
            await goto(pilot, "I3")
            assert app.selected == "I3"
            assert app.query_one("#cell-name", Label).content == "I3"
            assert app.query_one("#formula", Input).value == "=AVERAGE(B3:D3)"
            await pilot.press("left")
            await pilot.pause()
            assert app.selected == "H3"
            assert app.query_one("#formula", Input).value == "94"

    run(scenario)


def test_mouse_click_moves_the_cursor_without_editing(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await pilot.click(DataTable, offset=(20, 3))
            await pilot.pause()
            assert app.selected == "B3"
            assert not app.editing
            await pilot.click(DataTable, offset=(60, 6))
            await pilot.pause()
            assert app.selected == "E6"
            assert app.query_one("#formula", Input).value == "62"  # Dan's Quiz1

    run(scenario)


def test_editing_a_score_reports_the_hand_worked_count(grades):
    # Same numbers as test_incremental.py: loading recalculates all 111 cells,
    # and changing Alice's HW1 (B3) touches 9: B3, I3, K3, L3, K10..K13, K14.
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await type_over(pilot, "0")

            assert status(app) == "Recalculated 9 of 111 cells"
            assert app.flashed == {"B3", "I3", "K3", "L3", "K10", "K11", "K12", "K13", "K14"}
            assert app.sheet.get_text("B3") == "0"
            assert shown(app, 2, 1).plain == "0"  # B3
            assert shown(app, 2, 11).plain == "B"  # L3: 93.9 -> 87.57 drops A to B
            assert not app.editing

    run(scenario)


def test_editing_the_midterm_weight_touches_twenty_one_cells(grades):
    # G2, K2, K3..K9, L3..L9, K10..K13 and K14, as counted in test_incremental.py.
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "G2")
            await type_over(pilot, "0.3")
            assert status(app) == "Recalculated 21 of 111 cells"
            assert len(app.flashed) == 21

    run(scenario)


def test_editing_to_the_same_text_recalculates_nothing(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await type_over(pilot, "95")
            assert status(app) == "Recalculated 0 of 111 cells"

    run(scenario)


def test_escape_cancels_an_edit(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await pilot.press("enter", "end", "backspace", "backspace", "9", "9", "9")
            assert app.editing
            await pilot.press("escape")
            await pilot.pause()
            assert not app.editing
            assert app.sheet.get_text("B3") == "95"
            assert app.query_one("#formula", Input).value == "95"
            assert shown(app, 2, 1).plain == "95"
            assert status(app) == "Edit of B3 cancelled"
            assert isinstance(app.focused, DataTable)

    run(scenario)


def test_enter_edits_but_a_click_alone_does_not(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await pilot.click(DataTable, offset=(20, 3))
            await pilot.pause()
            assert not app.editing
            await pilot.press("enter")
            await pilot.pause()
            assert app.editing
            assert isinstance(app.focused, Input)

    run(scenario)


def test_selecting_a_cell_tints_what_it_reads_and_what_reads_it(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "I3")  # =AVERAGE(B3:D3), used by K3
            assert app.precedents == {"B3", "C3", "D3"}
            assert app.dependents == {"K3"}
            assert str(shown(app, 2, 1).style) == "on #1b4f8a"  # B3
            assert str(shown(app, 2, 10).style) == "on #8a5a12"  # K3
            assert str(shown(app, 2, 0).style) == ""  # A3, unrelated

            await pilot.press("right")  # J3: reads E3:F3, used by K3
            await pilot.pause()
            assert str(shown(app, 2, 1).style) == ""  # B3 no longer tinted
            assert str(shown(app, 2, 4).style) == "on #1b4f8a"  # E3

            legend = str(app.query_one("#legend", Static).content)
            assert "depends on" in legend and "used by" in legend
            assert "just recalculated" in legend and "error" in legend

    run(scenario)


def test_error_cells_are_red_and_others_are_not(tmp_path):
    async def scenario():
        app = SheetApp(copy_fixture(tmp_path, "cycles"))
        async with app.run_test(size=(120, 30)) as pilot:
            cycle = app.cell_text("A1")
            assert cycle.plain == "#CYCLE"
            assert [str(span.style) for span in cycle.spans] == ["bold red"]
            assert app.cell_text("B4").plain == "10"
            assert app.cell_text("B4").spans == []

            await goto(pilot, "B4")
            await type_over(pilot, "=1/0")
            assert app.cell_text("B4").plain == "#DIV/0!"
            assert [str(span.style) for span in app.cell_text("B4").spans] == ["bold red"]

    run(scenario)


def test_recalculated_cells_flash_then_return_to_normal(grades, monkeypatch):
    monkeypatch.setattr(SheetApp, "FLASH_SECONDS", 0.2)

    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await type_over(pilot, "0")
            assert str(shown(app, 2, 11).style) == FLASH_STYLE  # L3 was recalculated
            assert len(app.flashed) == 9
            await pilot.pause(0.6)
            assert app.flashed == frozenset()
            assert str(shown(app, 2, 11).style) == ""

    run(scenario)


def test_ctrl_s_saves_formulas_not_values(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await type_over(pilot, "0")
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert status(app) == "Saved 111 cells to grade_calculator.csv"

    run(scenario)

    with open(FIXTURES / "grade_calculator" / "input.csv", newline="") as f:
        expected = list(csv.reader(f))
    expected[2][1] = "0"
    with open(grades, newline="") as f:
        saved = list(csv.reader(f))
    assert saved == expected
    assert saved[2][8] == "=AVERAGE(B3:D3)"

    sheet, _, _ = load_csv(grades)
    assert sheet.get_display("L3") == "B"


def test_ctrl_q_quits(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            assert app.return_code is None
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert app.return_code == 0

    run(scenario)


def test_clicking_another_cell_during_an_edit_cancels_it(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await pilot.press("enter", "9")
            assert app.editing
            await pilot.click(DataTable, offset=(60, 6))
            await pilot.pause()
            assert not app.editing
            assert app.selected == "E6"
            assert app.sheet.get_text("B3") == "95"

    run(scenario)
