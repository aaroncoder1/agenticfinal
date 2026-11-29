import argparse
import sys

from .files import format_grid, load_csv


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m sheet", description="Open a CSV of formulas as a spreadsheet."
    )
    parser.add_argument("file", help="CSV file of cell text, formulas included")
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_grid",
        help="print the computed grid as plain text and exit",
    )
    args = parser.parse_args(argv)

    if args.print_grid:
        try:
            sheet, rows, cols = load_csv(args.file)
        except OSError as err:
            parser.error(str(err))
        sys.stdout.write(format_grid(sheet, rows, cols))
        return 0

    from .tui import SheetApp

    try:
        app = SheetApp(args.file)
    except OSError as err:
        parser.error(str(err))
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
