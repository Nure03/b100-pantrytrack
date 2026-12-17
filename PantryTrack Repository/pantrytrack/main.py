"""Start PantryTrack from the command line.

Usage:
    python main.py [--data FOLDER] [--date YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from pantrytrack.errors import DataFileError, ValidationError
from pantrytrack.menu import Menu
from pantrytrack.models import parse_date
from pantrytrack.storage import DataStore

ORGANISATION = "Kiez Pantry"


def date_argument(text: str) -> date:
    """Convert the --date option, giving argparse a readable message."""
    try:
        return parse_date(text)
    except ValidationError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def build_parser() -> argparse.ArgumentParser:
    """Return the parser for the command-line options."""
    parser = argparse.ArgumentParser(
        description="Stock and parcel management for a community food bank.")
    parser.add_argument("--data", default="data",
                        help="folder holding the CSV files (default: data)")
    parser.add_argument("--date", type=date_argument, default=date.today(),
                        help="run as if today were this date (YYYY-MM-DD)")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Load the data, run the menu and return an exit code."""
    args = build_parser().parse_args(argv)
    store = DataStore(args.data)
    try:
        bank = store.load(ORGANISATION)
    except DataFileError as exc:
        print(f"Could not load data: {exc}", file=sys.stderr)
        print("Correct the file or restore a backup, then try again.",
              file=sys.stderr)
        return 1
    Menu(bank, store, args.date).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
