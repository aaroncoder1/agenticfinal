# Spreadsheet Engine

A small spreadsheet engine: formula parsing, dependency tracking,
incremental recalculation, and cycle detection.

## Setup

Python 3.11 or newer.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

Try the demo spreadsheet in the terminal UI:

```
python -m sheet --demo
```

This copies `examples/grades.csv` to `demo/grades.csv` (creating `demo/` if
needed and overwriting any earlier copy, so every demo starts fresh), then
opens that copy. `Ctrl+S` saves into the copy and never touches the original
example. To pick up where you left off, reopen the saved copy (note that
`--demo` itself always starts over):

```
python -m sheet demo/grades.csv
```

`demo/` is in `.gitignore`. Open any other CSV by passing its path.

Print the computed grid as plain text and exit (handy for scripts):

```
python -m sheet examples/grades.csv --print
```

Keys: arrows or mouse to move. Just start typing to replace a cell's
contents (formulas start with `=`); `Enter` or `F2` edits the existing text,
and clicking the formula bar does too. While editing, `Enter` saves and moves
down, `Tab` saves and moves right, `Esc` cancels. `Delete` clears the cell,
`Ctrl+S` saves the formulas back to the CSV, `Ctrl+Q` or `F10` quits (press
twice if there are unsaved changes; use `F10` where the terminal swallows
`Ctrl+Q`, as VS Code's does on Mac). Selecting a cell tints the cells it depends on
(blue) and the cells that use it (amber); cells recalculated by an edit flash
yellow, and errors such as `#CYCLE` show in red.

`Ctrl+S` overwrites the file you opened, so use `--demo` (or a copy of your
own) rather than opening `examples/grades.csv` directly, and never open a
file under `tests/fixtures/`, which is read-only ground truth.

Run the tests:

```
python -m pytest
```

## Known limitations

- **A cell is `#CYCLE` if its formula text mentions a loop, even in an
  `IF` branch that is never taken.** Dependencies are static: they come
  from the formula text, not from which branch actually runs. With
  `A1` as a self-loop, Google Sheets returns `5` for
  `B1 = IF(1>0,5,A1)`; this engine shows `#CYCLE`. Matching Sheets
  would need dependencies that change with cell values. Tracked by the
  strict `xfail` test
  `test_sheets_ignores_a_loop_in_the_untaken_if_branch` in
  `tests/test_cycles.py`.

## Scope change
Pivoted from MixFlow (DJ setlist tool) because of licensing issues
with test audio. All test data here is created by me.
