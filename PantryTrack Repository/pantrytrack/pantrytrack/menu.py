"""The Menu class: a text interface for volunteers at the counter."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from .errors import PantryError, ValidationError
from .foodbank import FoodBank
from .models import (CATEGORIES, DATE_TYPES, DONOR_KINDS, MAX_HOUSEHOLD_SIZE,
                     parse_date)
from .storage import DataStore


def format_table(rows: list[dict]) -> str:
    """Return a list of dictionaries as aligned text columns."""
    if not rows:
        return "(nothing to show)"
    cells = [[str(key) for key in rows[0]]]
    cells += [[str(value) for value in row.values()] for row in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(cells[0]))]
    lines = ["  ".join(cell.ljust(width) for cell, width in zip(row, widths))
             for row in cells]
    lines.insert(1, "  ".join("-" * width for width in widths))
    return "\n".join(line.rstrip() for line in lines)


def required(text: str) -> str:
    """Accept any non-blank answer."""
    if not text:
        raise ValidationError("An answer is required")
    return text


def whole_number(low: int, high: int) -> Callable[[str], int]:
    """Return a converter that accepts whole numbers from low to high."""
    def convert(text: str) -> int:
        if not text.isdigit() or not low <= int(text) <= high:
            raise ValidationError(f"Enter a whole number from {low} to {high}")
        return int(text)
    return convert


def one_of(options: tuple[str, ...]) -> Callable[[str], str]:
    """Return a converter that accepts one of ``options`` in any case."""
    def convert(text: str) -> str:
        if text.lower() not in options:
            raise ValidationError(f"Choose one of: {', '.join(options)}")
        return text.lower()
    return convert


def category_set(text: str) -> frozenset[str]:
    """Turn an answer such as 'meat, dairy' into a set of categories."""
    chosen = {part.strip().lower() for part in text.split(",") if part.strip()}
    unknown = chosen - set(CATEGORIES)
    if unknown:
        raise ValidationError(
            f"Unknown category: {', '.join(sorted(unknown))}")
    return frozenset(chosen)


class Menu:
    """Text menu that lets a volunteer run PantryTrack from a terminal.

    Input and output functions are passed in, so the tests can drive the
    menu with scripted answers instead of a keyboard.
    """

    def __init__(self, bank: FoodBank, store: DataStore, today: date,
                 ask_user: Callable[[str], str] = input,
                 show: Callable[[str], None] = print) -> None:
        """Connect the menu to a food bank, its data store and a date."""
        self.bank = bank
        self.store = store
        self.today = today
        self._input = ask_user
        self._show = show
        self.options = {
            "1": ("Receive a donation", self.receive_donation),
            "2": ("Register a household", self.register_household),
            "3": ("Prepare a parcel", self.prepare_parcel),
            "4": ("Stock overview", self.stock_overview),
            "5": ("Expiry alerts", self.expiry_alerts),
            "6": ("Write off expired stock", self.write_off),
            "7": ("Reports", self.reports),
            "8": ("Save now", self.save),
            "9": ("Back up data files", self.backup),
        }

    def run(self) -> None:
        """Show the main menu until the volunteer chooses to exit."""
        self._show(f"PantryTrack | {self.bank.name} | "
                   f"{self.today:%a %d %b %Y}")
        try:
            while True:
                self._show("")
                for key, (label, _) in self.options.items():
                    self._show(f"  {key}  {label}")
                self._show("  0  Save and exit")
                choice = self._input("Choose an option: ").strip()
                if choice == "0":
                    break
                if choice not in self.options:
                    self._show("Please type one of the numbers shown.")
                    continue
                try:
                    self.options[choice][1]()
                except PantryError as exc:
                    self._show(f"Error: {exc}")
        except (KeyboardInterrupt, EOFError):
            self._show("\nInput closed.")
        try:
            self.save()
            self._show("Goodbye.")
        except PantryError as exc:
            self._show(f"Error: {exc}. Changes were NOT saved.")

    def ask(self, prompt: str, convert: Callable[[str], Any] = required,
            default: Any = None) -> Any:
        """Ask until ``convert`` accepts the answer; blank gives default."""
        while True:
            answer = self._input(prompt).strip()
            if not answer and default is not None:
                return default
            try:
                return convert(answer)
            except PantryError as exc:
                self._show(f"  {exc}. Please try again.")

    def confirm(self, prompt: str) -> bool:
        """Ask a yes or no question."""
        return self.ask(f"{prompt} (y/n): ", one_of(("y", "n"))) == "y"

    def receive_donation(self) -> None:
        """Book a donation into stock, adding a new donor if needed."""
        self._show(format_table([{"id": d.donor_id, "donor": d.name}
                                 for d in self.bank.donors.values()]))
        donor_id = self.ask("Donor id, or N for a new donor: ",
                            self._donor_or_new)
        if donor_id == "N":
            donor = self.bank.add_donor(
                self.ask("Donor name: "),
                self.ask(f"Kind ({'/'.join(DONOR_KINDS)}): ",
                         one_of(DONOR_KINDS)))
            self._show(f"Added donor {donor.donor_id}.")
            donor_id = donor.donor_id
        item = self.ask("Item, e.g. Pasta 500 g: ")
        category = self.ask(f"Category ({'/'.join(CATEGORIES)}): ",
                            one_of(CATEGORIES))
        quantity = self.ask("Number of items: ", whole_number(1, 1000))
        date_type = self.ask("Date label (use-by/best-before): ",
                             one_of(DATE_TYPES))
        expiry = self.ask("Date on the label (YYYY-MM-DD): ", parse_date)
        batch = self.bank.receive_donation(donor_id, item, category,
                                           quantity, expiry, date_type,
                                           self.today)
        self._show(f"Stored {batch.batch_id}: {quantity} x {batch.item}, "
                   f"may be issued until {batch.last_issue_date()}.")

    def register_household(self) -> None:
        """Register a household and show its weekly parcel."""
        size = self.ask("People in the household: ",
                        whole_number(1, MAX_HOUSEHOLD_SIZE))
        excluded = self.ask("Categories to leave out, comma separated "
                            "(Enter for none): ", category_set, frozenset())
        household = self.bank.register_household(size, excluded)
        plan = ", ".join(f"{category} {amount}" for category, amount
                         in household.parcel_plan().items())
        self._show(f"Registered {household.ref} ({size} people). "
                   f"Weekly parcel: {plan}.")

    def prepare_parcel(self) -> None:
        """Plan a parcel, show it, and record it if the volunteer agrees."""
        ref = self.ask("Household reference, e.g. H004: ")
        parcel = self.bank.plan_parcel(ref, self.today)
        rows = []
        for line in parcel.lines:
            batch = self.bank.inventory.get(line.batch_id)
            past = batch.expiry < self.today
            note = "past best-before: check" if past else ""
            rows.append({"batch": line.batch_id, "item": line.item,
                         "category": line.category, "qty": line.quantity,
                         "note": note})
        self._show(format_table(rows))
        self._show(f"Total: {parcel.total_items()} items")
        if parcel.shortfall:
            self._show("Short today: " + ", ".join(
                f"{category} {amount}"
                for category, amount in parcel.shortfall.items()))
        if not parcel.lines:
            self._show("Nothing in stock for this household today.")
        elif self.confirm("Hand over this parcel?"):
            self.bank.issue_parcel(parcel, self.today)
            self._show(f"Parcel {parcel.parcel_id} recorded for "
                       f"{parcel.household_ref}.")
        else:
            self._show("Parcel cancelled; stock unchanged.")

    def stock_overview(self) -> None:
        """Show issuable stock per category."""
        self._show(format_table(self.bank.stock_report(self.today)))

    def expiry_alerts(self) -> None:
        """List stock that must be handed out within a few days."""
        days = self.ask("Days ahead to check [3]: ", whole_number(0, 60), 3)
        batches = self.bank.inventory.expiring_within(days, self.today)
        self._show(format_table([
            {"batch": b.batch_id, "item": b.item, "category": b.category,
             "qty": b.quantity, "issue until": b.last_issue_date(),
             "days left": b.days_left(self.today)} for b in batches]))

    def write_off(self) -> None:
        """Show stock past its last issue date and write it off."""
        due = self.bank.inventory.unusable(self.today)
        if not due:
            self._show("No stock is past its last issue date.")
            return
        self._show(format_table([
            {"batch": b.batch_id, "item": b.item, "qty": b.quantity,
             "issue until": b.last_issue_date()} for b in due]))
        if self.confirm(f"Write off these {len(due)} batches?"):
            records = self.bank.write_off_expired(self.today)
            self._show(f"Written off {sum(r.quantity for r in records)} "
                       "items.")

    def reports(self) -> None:
        """Show the donor or activity report and offer a CSV export."""
        self._show("  1  Donor summary\n  2  Activity for a period")
        if self.ask("Report: ", one_of(("1", "2"))) == "1":
            title, rows = "donor-summary", self.bank.donor_report(self.today)
        else:
            start = self.ask("From (YYYY-MM-DD) [last 7 days]: ", parse_date,
                             self.today - timedelta(days=6))
            end = self.ask("To (YYYY-MM-DD) [today]: ", parse_date,
                           self.today)
            title, rows = "activity", self.bank.activity_report(start, end)
        self._show(format_table(rows))
        if rows and self.confirm("Export to CSV?"):
            path = self.store.export_report(title, rows, self.today)
            self._show(f"Report saved to {path}")

    def save(self) -> None:
        """Write all data to the CSV files."""
        self.store.save(self.bank)
        self._show(f"Data saved in {self.store.folder}.")

    def backup(self) -> None:
        """Copy the data files into a backup folder."""
        self._show(f"Backup written to {self.store.backup()}")

    def _donor_or_new(self, text: str) -> str:
        """Accept N for a new donor or the id of an existing donor."""
        if text.upper() == "N":
            return "N"
        return self.bank.donor(text).donor_id
