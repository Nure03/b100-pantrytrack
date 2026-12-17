"""The DataStore class: reading and writing PantryTrack's CSV files."""

from __future__ import annotations

import csv
import shutil
from collections.abc import Callable, Iterable
from datetime import date, datetime
from pathlib import Path
from typing import TypeVar

from .errors import DataFileError, PantryError
from .foodbank import FoodBank
from .inventory import Inventory
from .models import (Donor, Household, Parcel, StockBatch, WasteRecord,
                     parse_count, parse_date)

T = TypeVar("T")

FIELDS = {
    "stock.csv": ["batch_id", "item", "category", "quantity", "expiry",
                  "date_type", "donor_id", "received"],
    "households.csv": ["ref", "size", "excluded", "last_collected"],
    "donors.csv": ["donor_id", "name", "kind", "items_donated",
                   "last_donation"],
    "parcels.csv": ["parcel_id", "household_ref", "issued_on", "shortfall"],
    "parcel-lines.csv": ["parcel_id", "batch_id", "item", "category",
                         "quantity"],
    "waste.csv": ["batch_id", "item", "category", "quantity",
                  "written_off"],
}


def waste_from_row(row: dict[str, str]) -> WasteRecord:
    """Build a waste record from a CSV row."""
    return WasteRecord(row["batch_id"], row["item"], row["category"],
                       parse_count(row["quantity"]),
                       parse_date(row["written_off"]))


class DataStore:
    """Loads and saves a FoodBank as a folder of CSV files."""

    def __init__(self, folder: str | Path) -> None:
        """Use ``folder`` for data; it is created on the first save."""
        self.folder = Path(folder)

    def load(self, name: str) -> FoodBank:
        """Read every data file and return a FoodBank.

        A missing file simply means no records of that kind yet. A bad
        row stops the load with its file name and line number, because
        skipping it would let the next save delete it without warning.
        """
        lines: dict[str, list[dict[str, str]]] = {}
        for row in self._read("parcel-lines.csv", dict):
            lines.setdefault(row["parcel_id"], []).append(row)
        parcels = self._read(
            "parcels.csv", lambda r: Parcel.from_rows(
                r, lines.pop(r["parcel_id"], [])))
        if lines:
            raise DataFileError("parcel-lines.csv refers to unknown parcel "
                                f"{sorted(lines)[0]}")
        return FoodBank(
            name,
            Inventory(self._read("stock.csv", StockBatch.from_row)),
            self._read("households.csv", Household.from_row),
            self._read("donors.csv", Donor.from_row),
            parcels,
            self._read("waste.csv", waste_from_row))

    def save(self, bank: FoodBank) -> None:
        """Write every record of ``bank`` to its CSV file."""
        self._write("stock.csv",
                    (b.to_row() for b in bank.inventory.batches()))
        self._write("households.csv",
                    (h.to_row() for h in bank.households.values()))
        self._write("donors.csv", (d.to_row() for d in bank.donors.values()))
        self._write("parcels.csv", (p.to_row() for p in bank.parcels))
        self._write("parcel-lines.csv",
                    (row for p in bank.parcels for row in p.line_rows()))
        self._write("waste.csv", (w._asdict() for w in bank.waste))

    def backup(self) -> Path:
        """Copy the current data files into a time-stamped folder."""
        target = self.folder / "backups" / datetime.now().strftime(
            "%Y%m%d-%H%M%S")
        try:
            target.mkdir(parents=True, exist_ok=True)
            for filename in FIELDS:
                source = self.folder / filename
                if source.exists():
                    shutil.copy2(source, target / filename)
        except OSError as exc:
            raise DataFileError(f"Backup failed: {exc.strerror}") from exc
        return target

    def export_report(self, title: str, rows: list[dict],
                      on: date) -> Path:
        """Write report rows to reports/<title>-<date>.csv."""
        if not rows:
            raise DataFileError("The report is empty; nothing to export")
        path = self.folder / "reports" / f"{title}-{on.isoformat()}.csv"
        self._write_csv(path, list(rows[0]), rows)
        return path

    def _read(self, filename: str,
              build: Callable[[dict[str, str]], T]) -> list[T]:
        """Read ``filename`` and turn each row into an object."""
        path = self.folder / filename
        if not path.exists():
            return []
        try:
            with path.open(newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                missing = set(FIELDS[filename]) - set(reader.fieldnames or [])
                if missing:
                    raise DataFileError(f"{filename} is missing column(s): "
                                        f"{', '.join(sorted(missing))}")
                records = []
                for line, row in enumerate(reader, start=2):
                    try:
                        records.append(build(row))
                    except (ValueError, TypeError, PantryError) as exc:
                        raise DataFileError(
                            f"{filename}, line {line}: {exc}") from exc
                return records
        except OSError as exc:
            raise DataFileError(
                f"Cannot read {filename}: {exc.strerror}") from exc

    def _write(self, filename: str, rows: Iterable[dict]) -> None:
        """Write rows to one of the data files named in FIELDS."""
        self._write_csv(self.folder / filename, FIELDS[filename], rows)

    @staticmethod
    def _write_csv(path: Path, fieldnames: list[str],
                   rows: Iterable[dict]) -> None:
        """Write a CSV file safely via a temporary file.

        The data goes to a .tmp file first and replaces the real file only
        when writing has finished, so a crash half-way through a save
        cannot leave a truncated file behind.
        """
        temp = path.with_suffix(".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with temp.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
            temp.replace(path)
        except OSError as exc:
            raise DataFileError(
                f"Cannot write {path.name}: {exc.strerror}") from exc
