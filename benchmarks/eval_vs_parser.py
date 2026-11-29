"""Why formulas are parsed by hand instead of passed to eval().

Run from the repo root:  python3 benchmarks/eval_vs_parser.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from sheet import Sheet  # noqa: E402
from sheet.parser import ParseError, parse_formula  # noqa: E402
from sheet.tokenizer import TokenizeError  # noqa: E402

REJECTED = (TokenizeError, ParseError)


def heading(text):
    print(f"\n{text}\n{'-' * len(text)}")


def ours(formula):
    try:
        parse_formula(formula)
    except REJECTED as err:
        return f"REJECTED  {err}"
    return "accepted"


print("eval() vs the hand-written parser")

# 1. Code execution ---------------------------------------------------------
heading("1. A formula that is really Python")

malicious = "__import__('os').getcwd()"
print(f"Cell text:  ={malicious}\n")

# Deliberately unsafe: this is the behavior we are avoiding. The payload only
# reads the working directory, but it could just as easily be os.system(...).
executed = eval(malicious)  # noqa: S307
print(f"eval():     EXECUTED. Python imported os and returned {executed!r}")

try:
    parse_formula(malicious)
except REJECTED as err:
    print(f"parser:     REJECTED before evaluation: {err}")
else:
    raise SystemExit("BUG: the parser accepted a Python payload")

sheet = Sheet()
sheet.set("A1", "=" + malicious)
sheet.recalculate()
print(f"Sheet:      A1 displays {sheet.get_display('A1')!r}; no code ran")
assert executed and sheet.get_display("A1") == "#ERROR!"

print("\nOther payloads (not run through eval; our parser's verdict only):")
for payload in [
    "open('/etc/passwd').read()",
    "__import__('os').system('echo hi')",
    "().__class__.__bases__[0].__subclasses__()",
    "exec('import os')",
]:
    verdict = ours(payload)
    assert verdict.startswith("REJECTED"), payload
    print(f"  {payload:<45} {verdict}")

# 2. Dependencies -----------------------------------------------------------
heading("2. Which cells does a formula use?")


class Spy(dict):
    """Namespace that records every name Python looks up while evaluating."""

    def __init__(self):
        super().__init__()
        self.seen = []

    def __missing__(self, key):
        self.seen.append(key)
        return 1


def spy_on(expr):
    spy = Spy()
    try:
        value = eval(expr, {"__builtins__": {}}, spy)  # noqa: S307
    except Exception as err:
        return f"{type(err).__name__}: {err}"
    return f"value {value}, names looked up: {spy.seen}"


def compile_names(expr):
    try:
        return list(compile(expr, "<cell>", "eval").co_names)
    except SyntaxError as err:
        return f"SyntaxError: {err.msg}"


formula = "A1*(B2+3)"
print(f"Cell text:  ={formula}\n")
print(f"parser:     cells() -> {sorted(parse_formula(formula).cells())}")
try:
    eval(formula)  # noqa: S307
except NameError as err:
    print(f"eval():     NameError: {err}  (eval returns a value, never a list of cells)")

print("\nWorkarounds for eval(), and where they stop working:")
print(f"  compile().co_names  on A1*(B2+3):       {compile_names(formula)}")
print(f"  spy namespace       on A1*(B2+3):       {spy_on(formula)}")

ranged = "SUM(A1:B3)"
print(f"\n  A range, ={ranged}")
print(f"    parser:                {len(parse_formula(ranged).cells())} cells "
      f"{sorted(parse_formula(ranged).cells())}")
print(f"    compile().co_names:    {compile_names(ranged)}")

branch_py, branch_sheet = "5 if 1 > 0 else A1", "IF(1>0,5,A1)"
print(f"\n  A branch that is never taken, ={branch_sheet} (Python spelling: {branch_py})")
print(f"    parser:                {sorted(parse_formula(branch_sheet).cells())}")
print(f"    spy namespace:         {spy_on(branch_py)}")

assert parse_formula(formula).cells() == {"A1", "B2"}
assert len(parse_formula(ranged).cells()) == 6
assert parse_formula(branch_sheet).cells() == {"A1"}
assert isinstance(compile_names(ranged), str)  # SyntaxError, not a list of names

print(
    "\nSummary: eval() ran attacker-chosen code, and returns only a value."
    "\nIts workarounds find plain names but not ranges (A1:B3 is a syntax"
    "\nerror), and tracing at run time misses branches that are never taken."
    "\nThe parser rejected the code at tokenization and lists every cell a"
    "\nformula mentions, ranges included, before anything is computed."
)
