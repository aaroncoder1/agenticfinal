# Spreadsheet Engine

A small spreadsheet engine: formula parsing, dependency tracking,
incremental recalculation, and cycle detection.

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
