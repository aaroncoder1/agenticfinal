"""Compare full vs incremental recalculation and write benchmarks/results.md.

Run from the repo root:  python3 benchmarks/recalc_bench.py
"""

import csv
import datetime
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from sheet import Sheet  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results.md"
GRADE_INPUT = ROOT / "tests" / "fixtures" / "grade_calculator" / "input.csv"
MODES = ("full", "incremental")


def col_name(index):
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def chain_scenario(n=10_000):
    inputs = {"A1": "1"}
    for i in range(2, n + 1):
        inputs[f"A{i}"] = f"=A{i - 1}+1"
    cell = f"A{n - 10}"
    return {
        "name": f"{n:,}-cell chain",
        "edit": f"{cell} (10 cells from the end)",
        "inputs": inputs,
        "cell": cell,
        "changed": f"=A{n - 11}+100",
        "runs": 9,
        "expected_counts": {"full": n, "incremental": 11},
    }


def grid_scenario(n=100):
    inputs = {}
    for r in range(n):
        for c in range(n):
            up, left = f"{col_name(c)}{r}", f"{col_name(c - 1)}{r + 1}"
            if r == 0 and c == 0:
                text = "=1"
            elif r == 0:
                text = f"={left}+1"
            elif c == 0:
                text = f"={up}+1"
            else:
                text = f"={up}+{left}"
            inputs[f"{col_name(c)}{r + 1}"] = text
    mid = n // 2
    cell = f"{col_name(mid)}{mid + 1}"
    return {
        "name": f"{n}x{n} formula grid",
        "edit": f"{cell} (centre; each cell = up + left)",
        "inputs": inputs,
        "cell": cell,
        "changed": inputs[cell] + "+1000",
        "runs": 9,
        # Downstream of the centre cell: every cell at or below and right of it.
        "expected_counts": {"full": n * n, "incremental": (n - mid) ** 2},
    }


def grade_scenario():
    inputs = {}
    with open(GRADE_INPUT, newline="", encoding="utf-8") as f:
        for r, row in enumerate(csv.reader(f)):
            for c, text in enumerate(row):
                if text:
                    inputs[f"{col_name(c)}{r + 1}"] = text
    return {
        "name": "grade calculator",
        "edit": "B3 (Alice's HW1: 95 -> 0)",
        "inputs": inputs,
        "cell": "B3",
        "changed": "0",
        "runs": 301,
        "expected_counts": {"full": 111, "incremental": 9},
    }


def build(mode, inputs):
    sheet = Sheet(mode=mode)
    for name, text in inputs.items():
        sheet.set(name, text)
    sheet.recalculate()
    return sheet


def snapshot(sheet, names):
    return {name: sheet.get_display(name) for name in names}


def time_edits(sheet, cell, original, changed, runs):
    seconds, counts = [], set()
    for i in range(runs):
        text = original if i % 2 == 0 else changed
        start = time.perf_counter()
        sheet.set(cell, text)
        sheet.recalculate()
        seconds.append(time.perf_counter() - start)
        counts.add(sheet.last_recalc_count)
    assert len(counts) == 1, f"recalculated cell count varied: {counts}"
    return statistics.median(seconds), counts.pop()


def run(scenario):
    inputs, cell = scenario["inputs"], scenario["cell"]
    original, changed = inputs[cell], scenario["changed"]
    names = list(inputs)
    sheets = {mode: build(mode, inputs) for mode in MODES}
    assert snapshot(sheets["full"], names) == snapshot(sheets["incremental"], names), (
        f"{scenario['name']}: modes differ after the initial load"
    )

    # One untimed edit in both modes: warms up and checks the first edit agrees.
    for sheet in sheets.values():
        sheet.set(cell, changed)
        sheet.recalculate()
    assert snapshot(sheets["full"], names) == snapshot(sheets["incremental"], names), (
        f"{scenario['name']}: modes differ after the first edit"
    )

    result = {}
    for mode, sheet in sheets.items():
        # Timed edits alternate original/changed, starting by reverting.
        seconds, count = time_edits(sheet, cell, original, changed, scenario["runs"])
        assert count == scenario["expected_counts"][mode], (
            f"{scenario['name']} {mode}: recalculated {count}, "
            f"expected {scenario['expected_counts'][mode]}"
        )
        result[mode] = (seconds, count)

    assert snapshot(sheets["full"], names) == snapshot(sheets["incremental"], names), (
        f"{scenario['name']}: modes differ after the timed edits"
    )
    return result


def fmt_ms(seconds):
    return f"{seconds * 1000:,.3f}"


def fmt_speedup(full, incremental):
    ratio = full / incremental
    return f"{ratio:,.0f}x" if ratio >= 10 else f"{ratio:.1f}x"


def main():
    scenarios = [chain_scenario(), grid_scenario(), grade_scenario()]
    rows, notes = [], []
    for scenario in scenarios:
        print(f"running {scenario['name']} ...", flush=True)
        result = run(scenario)
        (full_s, full_n), (inc_s, inc_n) = result["full"], result["incremental"]
        rows.append(
            f"| {scenario['name']} | {len(scenario['inputs']):,} | {scenario['edit']} | "
            f"{full_n:,} | {fmt_ms(full_s)} | {inc_n:,} | {fmt_ms(inc_s)} | "
            f"{fmt_speedup(full_s, inc_s)} |"
        )
        notes.append(f"- {scenario['name']}: median of {scenario['runs']} edits per mode")

    lines = [
        "# Recalculation benchmark: full vs incremental",
        "",
        f"Generated by `benchmarks/recalc_bench.py` on {datetime.date.today()} "
        f"(Python {platform.python_version()}, {platform.system()} {platform.machine()}).",
        "",
        "Each timing is one edit: `set()` plus `recalculate()`. "
        "Cells recalculated is `Sheet.last_recalc_count`. "
        "For every scenario, both modes were checked to show identical values for "
        "every cell after the initial load, after the first edit, and after all "
        "timed edits.",
        "",
        "| Scenario | Cells | Edit | Full: cells | Full: ms | Incremental: cells "
        "| Incremental: ms | Speedup |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
        *rows,
        "",
        *notes,
        "",
    ]
    text = "\n".join(lines)
    RESULTS.write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"wrote {RESULTS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
