import argparse
import shutil
import sys
from pathlib import Path

from .files import format_grid, load_csv

REPO_ROOT = Path(__file__).resolve().parents[2]


def prepare_demo(root: Path = REPO_ROOT) -> Path:
    """Replace demo/grades.csv with a fresh copy of examples/grades.csv."""
    target = root / "demo" / "grades.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "examples" / "grades.csv", target)
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m sheet", description="Open a CSV of formulas as a spreadsheet."
    )
    parser.add_argument(
        "file", nargs="?", help="CSV file of cell text, formulas included"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="open a fresh copy of examples/grades.csv, saved as demo/grades.csv",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_grid",
        help="print the computed grid as plain text and exit",
    )
    args = parser.parse_args(argv)

    if args.demo:
        if args.file:
            parser.error("--demo opens its own file; do not also pass one")
        try:
            path = prepare_demo()
        except OSError as err:
            parser.error(str(err))
    elif args.file is None:
        parser.error("a CSV file is required unless --demo is given")
    else:
        path = args.file

    if args.print_grid:
        try:
            sheet, rows, cols = load_csv(path)
        except OSError as err:
            parser.error(str(err))
        sys.stdout.write(format_grid(sheet, rows, cols))
        return 0

    from .tui import SheetApp

    try:
        app = SheetApp(path)
    except OSError as err:
        parser.error(str(err))
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
