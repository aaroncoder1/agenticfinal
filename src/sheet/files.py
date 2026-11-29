import csv
import re
from pathlib import Path

from .sheet import Sheet

_NAME = re.compile(r"([A-Z]+)([0-9]+)")


def col_name(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def col_index(letters: str) -> int:
    index = 0
    for ch in letters:
        index = index * 26 + ord(ch) - 64
    return index - 1


def cell_name(row: int, col: int) -> str:
    return f"{col_name(col)}{row + 1}"


def load_csv(path: str | Path, mode: str = "incremental") -> tuple[Sheet, int, int]:
    """Read a CSV of raw cell text into a recalculated Sheet; also return its shape."""
    with open(path, newline="", encoding="utf-8") as f:
        grid = list(csv.reader(f))
    sheet = Sheet(mode=mode)
    for r, row in enumerate(grid):
        for c, text in enumerate(row):
            sheet.set(cell_name(r, c), text)
    sheet.recalculate()
    return sheet, len(grid), max((len(row) for row in grid), default=0)


def used_shape(sheet: Sheet) -> tuple[int, int]:
    """Rows and columns needed to hold every non-blank cell."""
    rows = cols = 0
    for name in sheet.cells():
        letters, digits = _NAME.fullmatch(name).groups()
        rows = max(rows, int(digits))
        cols = max(cols, col_index(letters) + 1)
    return rows, cols


def save_csv(sheet: Sheet, path: str | Path) -> None:
    """Write every cell's raw text (formulas, not values) back to CSV."""
    rows, cols = used_shape(sheet)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        for r in range(rows):
            writer.writerow([sheet.get_text(cell_name(r, c)) for c in range(cols)])


def format_grid(sheet: Sheet, rows: int, cols: int) -> str:
    """The computed grid as aligned plain text, columns separated by ' | '."""
    body = [[sheet.get_display(cell_name(r, c)) for c in range(cols)] for r in range(rows)]
    headers = [col_name(c) for c in range(cols)]
    widths = [
        max([len(headers[c])] + [len(row[c]) for row in body]) for c in range(cols)
    ]
    label_width = len(str(rows))

    def line(label: str, cells: list[str]) -> str:
        padded = [cell.ljust(widths[c]) for c, cell in enumerate(cells)]
        return f"{label.rjust(label_width)} | " + " | ".join(padded)

    out = [line("", headers)]
    out.append("-" * label_width + "-+-" + "-+-".join("-" * w for w in widths))
    out.extend(line(str(r + 1), row) for r, row in enumerate(body))
    return "\n".join(out) + "\n"
