# Test fixtures

**Read-only ground truth.** Expected values come from Google Sheets. If a test
fails, fix the engine, never the fixture.

## Layout

One directory per test sheet, holding exactly two CSVs:

```
tests/fixtures/<scenario_name>/
  input.csv      # what was typed into the sheet
  expected.csv   # what Google Sheets displayed
```

Both files have the same dimensions. Row 1 / column 1 is cell `A1`. No header
row, no row/column labels.

## input.csv

Each field is exactly what a user would type into the cell: `5`, `hello`,
`=A1*(B2+3)`. Formulas keep their leading `=`. An empty field is a blank cell.

## expected.csv

Each field is the displayed result of the same cell in `input.csv`:

- Literals echo themselves.
- Formulas hold their computed value.
- Booleans (from comparisons / `IF`) are `TRUE` / `FALSE`.
- Errors are the literal strings `#DIV/0!`, `#REF!`, `#CYCLE`.
- An empty field means blank / empty result.

## How expected.csv is produced

1. Write `input.csv` by hand. It is the source of truth.
2. In Google Sheets: File > Import > upload `input.csv`, with "Convert text to
   numbers, dates, and formulas" checked, so formulas are evaluated.
3. Format number cells with extra decimals (so display rounding does not
   hide precision), then File > Download > CSV.
4. Apply the cycle rule below, then save as `expected.csv`.

Sheets' CSV export contains computed values, not formulas, which is why
`input.csv` cannot be exported from Sheets and is authored by hand.

## Cycles: the one deliberate edit

`#CYCLE` is not a Google Sheets error. Sheets shows `#REF!` on cells in a
circular reference. **Sheets `#REF!` caused by a circular dependency is
recorded as `#CYCLE`.** Sheets still decides which cells are in the cycle; we
only rename the error. Dependents of a cycle cell also show `#REF!` in Sheets
and are likewise recorded as `#CYCLE`, since errors propagate. A `#REF!` from
any other cause (for example an invalid reference) stays `#REF!`.

## Comparison rule

The test harness compares each cell of engine output to `expected.csv`:

- If both sides are numbers: `math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)`.
- Otherwise: exact string equality (text, `TRUE`/`FALSE`, error strings).

"Number" means a strict decimal/scientific literal, not Python's `float()`
rules, so a text cell containing `nan` or `inf` is compared as text.
