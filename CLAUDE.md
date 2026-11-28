# Spreadsheet Engine

Python spreadsheet engine (class final project). Cells hold numbers, text, or
formulas like `=A1*(B2+3)`. Supports `+ - * /`, parentheses, cell refs, ranges
(`A1:A10`), `SUM AVERAGE MIN MAX COUNT IF`, and comparisons. Errors: `#DIV/0!`,
`#REF!`, `#CYCLE`. Recalculation is incremental: when a cell changes, only
dependents are recalculated, in dependency order. CLI interface.

## Rules

- **Never modify anything in `tests/fixtures/`.** Those expected values come
  from Google Sheets and are the ground truth. If a test fails, fix the
  engine, never the fixture.
- **No `eval()` / `exec()` on formula text.** Use a hand-written parser.
- **No third-party spreadsheet or formula libraries.**
- **Run the tests before saying a task is done.** (`python -m pytest`)
- **Small, focused changes.** The user commits after each step; do not commit
  unless asked.

## Layout

- `src/sheet/` — the package
- `tests/` — pytest tests
- `tests/fixtures/` — Google Sheets ground truth (read-only; see its README)
- `benchmarks/` — performance scripts
- `NOTES.md` — the user's notes

## Fixture comparison rule

Numbers compare with `math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)`. Text
and error strings compare exactly. Full format in `tests/fixtures/README.md`.
