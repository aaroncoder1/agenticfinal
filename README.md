# Spreadsheet Engine

A small spreadsheet engine: formula parsing, dependency tracking,
incremental recalculation, and cycle detection.

## Setup

Requirements: Python 3.11 or newer (developed on 3.11.7), and a terminal that
supports colour; mouse support is optional. Dependencies are declared in
`pyproject.toml` and installed by the command below: `textual==8.2.8`
(pinned, for the terminal UI) and `pytest>=8` (tests). Developed and tested
on macOS; the code uses only `pathlib`/`shutil` and no shell commands, so it
is intended to run on Linux and Windows too (not yet tried there). No
configuration, environment variables, accounts or API keys.

```
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Nothing here talks to an external service. The only network use is
`pip install`. All inputs are local files committed to the repo:
`examples/grades.csv` for the demo, and `tests/fixtures/` for the expected
values, which were recorded from Google Sheets ahead of time and are read as
plain CSV (see `tests/fixtures/README.md`). No credentials or Sheets access
are needed to run anything.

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
`Ctrl+Z` undoes and `Ctrl+Y` redoes cell edits,
`Ctrl+S` saves the formulas back to the CSV, `Ctrl+Q` or `F10` quits (press
twice if there are unsaved changes; use `F10` where the terminal swallows
`Ctrl+Q`, as VS Code's does on Mac). Selecting a cell tints the cells it depends on
(blue) and the cells that use it (amber); cells recalculated by an edit flash
yellow, and errors such as `#CYCLE` show in red.

`Ctrl+S` overwrites the file you opened, so use `--demo` (or a copy of your
own) rather than opening `examples/grades.csv` directly, and never open a
file under `tests/fixtures/`, which is read-only ground truth.

## Checks

Run the tests (379 pass; the 2 expected failures are the documented
limitation below):

```
python -m pytest
```

Benchmarks, run from the repo root. Their results are committed next to the
scripts:

```
python benchmarks/recalc_bench.py        # full vs incremental recalculation
python benchmarks/eval_vs_parser.py > benchmarks/eval_vs_parser_output.txt
```

- `recalc_bench.py` rewrites `benchmarks/results.md` (the committed copy shows
  the numbers we cite). On a rerun, the "cells recalculated" columns match
  exactly; the millisecond timings vary by roughly 10% between runs and
  machines. `git diff benchmarks/results.md` shows the comparison, and
  `git checkout benchmarks/results.md` restores the committed copy.
- `eval_vs_parser.py` is deterministic with no seed. A rerun differs from
  `benchmarks/eval_vs_parser_output.txt` only on the line where `eval()`
  prints the current directory.

Quick demo rehearsal from a clean checkout: install as above, run
`python -m pytest`, then `python -m sheet --demo`. Arrow to `B3` (Alice's
HW1), type `0` and press `Enter`: 9 cells flash yellow, the status line
reads "Recalculated 9 of 111 cells", and her letter grade in `L3` drops from
A to B. Press `Ctrl+Z` to undo it, `Ctrl+S` to save, and `F10` to quit.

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
