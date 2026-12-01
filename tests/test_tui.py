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


def click_offset(app, name):
    """Pixel offset inside the grid of a cell's middle, whatever the column widths."""
    grid = app.query_one(DataTable)
    letters = name.rstrip("0123456789")
    row = int(name[len(letters):])
    widths = [c.get_render_width(grid) for c in grid.columns.values()]
    col = col_index(letters)
    return (grid._row_label_column_width + sum(widths[:col]) + 2, row)


def status(app):
    return str(app.query_one("#status", Static).content)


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
            await pilot.click(DataTable, offset=click_offset(app, "B3"))
            await pilot.pause()
            assert app.selected == "B3"
            assert not app.editing
            await pilot.click(DataTable, offset=click_offset(app, "E6"))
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
            await pilot.click(DataTable, offset=click_offset(app, "B3"))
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


def test_f10_quits_like_ctrl_q_with_the_same_unsaved_guard(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            assert "F10" in str(app.query_one("#hints", Static).content)
            await goto(pilot, "B3")
            await type_over(pilot, "0")
            await pilot.press("f10")
            await pilot.pause()
            assert app.return_code is None
            assert "Unsaved changes" in status(app)
            await pilot.press("f10")
            await pilot.pause()
            assert app.return_code == 0

    run(scenario)


def test_f10_quits_a_clean_sheet_immediately(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await pilot.press("f10")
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
            await pilot.click(DataTable, offset=click_offset(app, "E6"))
            await pilot.pause()
            assert not app.editing
            assert app.selected == "E6"
            assert app.sheet.get_text("B3") == "95"

    run(scenario)


def test_typing_on_a_cell_starts_an_edit_replacing_its_contents(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await pilot.press("7", "0")
            assert app.editing
            assert app.query_one("#formula", Input).value == "70"
            await pilot.press("enter")
            await pilot.pause()
            assert app.sheet.get_text("B3") == "70"
            assert not app.editing
            assert app.selected == "B4"  # Enter moves down
            assert isinstance(app.focused, DataTable)

    run(scenario)


def test_typing_a_formula_and_tab_moves_right(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "N3")
            await pilot.press(*"=B3+C3", "tab")
            await pilot.pause()
            assert app.sheet.get_text("N3") == "=B3+C3"
            assert shown(app, 2, 13).plain == "195"
            assert app.selected == "N3"  # already the last column, so Tab stays put
            assert not app.editing

    run(scenario)


def test_f2_edits_existing_text_keeping_it(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "I3")
            await pilot.press("f2")
            assert app.editing
            assert app.query_one("#formula", Input).value == "=AVERAGE(B3:D3)"

    run(scenario)


def test_clicking_the_formula_bar_starts_an_edit(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "I3")
            await pilot.click("#formula")
            await pilot.pause()
            assert app.editing
            assert isinstance(app.focused, Input)
            await pilot.press("escape")
            await pilot.pause()
            assert not app.editing

    run(scenario)


def test_delete_clears_the_cell_and_recalculates(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await pilot.press("delete")
            await pilot.pause()
            assert app.sheet.get_text("B3") == ""
            assert shown(app, 2, 1).plain == ""
            assert status(app) == "Recalculated 9 of 110 cells"

    run(scenario)


def test_bad_formula_shows_an_error_in_the_cell_and_status(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await type_over(pilot, "=1/0")
            assert shown(app, 2, 1).plain == "#DIV/0!"
            assert "B3 shows #DIV/0!" in status(app)

    run(scenario)


def test_unsaved_changes_mark_the_title_and_guard_quit(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            assert not app.dirty
            await goto(pilot, "B3")
            await type_over(pilot, "0")
            assert app.dirty
            assert "unsaved" in str(app.query_one("#title", Static).content)
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert app.return_code is None
            assert "Unsaved changes" in status(app)
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert not app.dirty
            assert "unsaved" not in str(app.query_one("#title", Static).content)
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert app.return_code == 0

    run(scenario)


def test_long_decimals_are_rounded_and_numbers_right_aligned(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            assert app.sheet.get_display("I5") == "72.33333333333333"
            assert shown(app, 4, 8).plain == "72.3333"
            assert shown(app, 4, 8).justify == "right"
            assert shown(app, 4, 0).justify == "left"

    run(scenario)


def test_ctrl_z_undoes_edits_in_order_and_ctrl_y_redoes(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await pilot.press("ctrl+z")
            assert status(app) == "Nothing to undo"

            await goto(pilot, "B3")
            await type_over(pilot, "0")
            await pilot.press("up", "up", "up")  # Enter left us on B4; wander off to B1
            await type_over(pilot, "Hw")
            await pilot.press("ctrl+z")
            await pilot.pause()
            assert app.sheet.get_text("B1") == "HW1"
            assert app.selected == "B1"
            assert status(app).startswith("Undid B1  |  Recalculated")

            await pilot.press("ctrl+z")
            await pilot.pause()
            assert app.sheet.get_text("B3") == "95"
            assert app.selected == "B3"  # jumps to the restored cell
            assert shown(app, 2, 11).plain == "A"  # L3 recalculated back to A
            assert status(app) == "Undid B3  |  Recalculated 9 of 111 cells"

            await pilot.press("ctrl+z")
            assert status(app) == "Nothing to undo"

            await pilot.press("ctrl+y")
            await pilot.pause()
            assert app.sheet.get_text("B3") == "0"
            assert shown(app, 2, 11).plain == "B"
            assert status(app).startswith("Redid B3")

    run(scenario)


def test_a_new_edit_discards_the_redo_history_and_clear_is_undoable(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await pilot.press("delete")
            assert app.sheet.get_text("B3") == ""
            await pilot.press("ctrl+z")
            await pilot.pause()
            assert app.sheet.get_text("B3") == "95"

            await type_over(pilot, "50")
            await pilot.press("ctrl+y")
            assert status(app) == "Nothing to redo"

    run(scenario)


def test_ctrl_z_is_ignored_while_editing(grades):
    async def scenario():
        app = SheetApp(grades)
        async with app.run_test(size=(200, 40)) as pilot:
            await goto(pilot, "B3")
            await type_over(pilot, "0")
            await pilot.press("up", "enter")  # Enter moved us to B4; back to B3 and edit
            assert app.editing
            await pilot.press("ctrl+z")
            await pilot.pause()
            assert app.sheet.get_text("B3") == "0"

    run(scenario)
