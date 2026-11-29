import os
import subprocess
import sys
from pathlib import Path

import pytest

from sheet import Sheet
from sheet.__main__ import main
from sheet.files import (
    cell_name,
    col_index,
    col_name,
    format_grid,
    load_csv,
    save_csv,
    used_shape,
)
from test_fixtures import SCENARIOS, matches, read_grid

FIXTURES = Path(__file__).parent / "fixtures"
SRC = Path(__file__).parent.parent / "src"


@pytest.mark.parametrize("index, letters", [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ"), (702, "AAA")])
def test_column_letters_round_trip(index, letters):
    assert col_name(index) == letters
    assert col_index(letters) == index


def test_cell_name_is_zero_based_row_and_column():
    assert cell_name(0, 0) == "A1"
    assert cell_name(13, 11) == "L14"


def test_used_shape_covers_every_non_blank_cell():
    sheet = Sheet()
    assert used_shape(sheet) == (0, 0)
    sheet.set("C2", "x")
    sheet.set("A5", "y")
    assert used_shape(sheet) == (5, 3)


@pytest.mark.parametrize("name", SCENARIOS)
def test_save_then_load_keeps_every_cell(name, tmp_path):
    sheet, _, _ = load_csv(FIXTURES / name / "input.csv")
    saved = tmp_path / "saved.csv"
    save_csv(sheet, saved)
    reloaded, _, _ = load_csv(saved)
    assert reloaded.cells() == sheet.cells()
    for cell in sheet.cells():
        assert reloaded.get_text(cell) == sheet.get_text(cell)
        assert reloaded.get_display(cell) == sheet.get_display(cell)


def test_save_writes_formulas_and_quotes_them(tmp_path):
    sheet = Sheet()
    sheet.set("A1", "5")
    sheet.set("B1", '=IF(A1>1,"big","small")')
    sheet.recalculate()
    path = tmp_path / "out.csv"
    save_csv(sheet, path)
    assert path.read_bytes() == b'5,"=IF(A1>1,""big"",""small"")"\n'


def test_format_grid_layout():
    sheet = Sheet()
    sheet.set("A1", "7")
    sheet.set("B1", "=A1*2")
    sheet.set("A2", "hello")
    sheet.recalculate()
    assert format_grid(sheet, 2, 2) == (
        "  | A     | B \n"
        "--+-------+---\n"
        "1 | 7     | 14\n"
        "2 | hello |   \n"
    )


def parse_printed(text, cols):
    lines = text.splitlines()
    assert lines[1].replace("-", "").replace("+", "") == ""
    grid = []
    for line in lines[2:]:
        parts = [cell.strip() for cell in line.split(" | ")]
        grid.append(parts[1:] + [""] * (cols - len(parts) + 1))
    return grid


@pytest.mark.parametrize("name", SCENARIOS)
def test_print_matches_the_google_sheets_values(name, capsys):
    assert main([str(FIXTURES / name / "input.csv"), "--print"]) == 0
    expected = read_grid(FIXTURES / name / "expected.csv")
    printed = parse_printed(capsys.readouterr().out, len(expected[0]))
    assert len(printed) == len(expected)
    for r, row in enumerate(expected):
        for c, want in enumerate(row):
            assert matches(want, printed[r][c]), f"{cell_name(r, c)}: {want!r} vs {printed[r][c]!r}"


def test_print_shows_cycle_cells(capsys):
    main([str(FIXTURES / "cycles" / "input.csv"), "--print"])
    out = capsys.readouterr().out
    assert out.count("#CYCLE") == 13


def test_missing_file_is_a_clean_usage_error(capsys):
    with pytest.raises(SystemExit) as info:
        main(["no-such-file.csv", "--print"])
    assert info.value.code == 2
    assert "no-such-file.csv" in capsys.readouterr().err


def test_python_dash_m_print_runs_as_a_script():
    result = subprocess.run(
        [sys.executable, "-m", "sheet", str(FIXTURES / "basic_arithmetic" / "input.csv"), "--print"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(SRC)},
    )
    assert result.returncode == 0
    row1, row2 = (line.split(" | ") for line in result.stdout.splitlines()[2:4])
    assert [cell.strip() for cell in row1[1:]] == ["10", "4", "2"]
    assert [cell.strip() for cell in row2[1:]] == ["14", "6", "40"]


@pytest.mark.parametrize("name", SCENARIOS)
def test_load_csv_reports_the_file_shape(name):
    grid = read_grid(FIXTURES / name / "input.csv")
    _, rows, cols = load_csv(FIXTURES / name / "input.csv")
    assert (rows, cols) == (len(grid), len(grid[0]))
