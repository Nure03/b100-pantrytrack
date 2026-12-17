"""Domain classes for PantryTrack: stock, households, donors and parcels.

These classes hold the food bank's rules: how long an item may be handed
out, how big a weekly parcel is and how often a household may collect.
They know nothing about files or the menu, so each rule can be tested on
its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import NamedTuple

from .errors import CollectionLimitError, StockError, ValidationError

CATEGORIES = ("produce", "bakery", "dairy", "meat", "dry", "tinned")
DATE_TYPES = ("use-by", "best-before")
DONOR_KINDS = ("supermarket", "bakery", "farm", "individual", "other")

# Items per person in one weekly parcel.
PARCEL_TEMPLATE = {
    "produce": 2, "bakery": 1, "dairy": 1, "meat": 1, "dry": 2, "tinned": 2,
}
# Households larger than this receive the parcel for this many people.
PARCEL_SIZE_CAP = 6
# Days a best-before item may still be handed out after its date. Only
# long-life categories get grace; use-by food never does.
BEST_BEFORE_GRACE = {"dry": 30, "tinned": 30}
# Use-by food must leave the shelf this many days before its date, so the
# household still has time to eat it.
USE_BY_MARGIN = timedelta(days=1)
# Minimum gap between two collections by the same household.
COLLECTION_INTERVAL = timedelta(days=7)
MAX_HOUSEHOLD_SIZE = 15


def parse_date(text: str) -> date:
    """Return the date written as YYYY-MM-DD in ``text``."""
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise ValidationError(
            f"'{text}' is not a date in the form YYYY-MM-DD") from None


def parse_count(text: str, label: str = "quantity") -> int:
    """Return the whole number in ``text``, naming ``label`` if it fails."""
    try:
        return int(text)
    except (TypeError, ValueError):
        raise ValidationError(
            f"{label} must be a whole number, not '{text}'") from None


def parse_optional_date(text: str) -> date | None:
    """Return the date in ``text``, or None when ``text`` is blank."""
    return parse_date(text) if text.strip() else None


def iso_or_blank(value: date | None) -> str:
    """Return a date as YYYY-MM-DD, or an empty string for None."""
    return value.isoformat() if value else ""


def check_choice(value: str, allowed: tuple[str, ...], label: str) -> str:
    """Return ``value`` if it is one of ``allowed``; raise otherwise."""
    if value not in allowed:
        raise ValidationError(
            f"Unknown {label} '{value}'; choose from {', '.join(allowed)}")
    return value


@dataclass
class StockBatch:
    """A quantity of one donated item that shares a single date label."""

    batch_id: str
    item: str
    category: str
    quantity: int
    expiry: date
    date_type: str
    donor_id: str
    received: date

    def __post_init__(self) -> None:
        """Validate the batch as soon as it is created or loaded."""
        self.item = self.item.strip()
        if not self.item:
            raise ValidationError("Item name cannot be empty")
        check_choice(self.category, CATEGORIES, "category")
        check_choice(self.date_type, DATE_TYPES, "date type")
        if self.quantity < 0:
            raise ValidationError("Quantity cannot be negative")

    def last_issue_date(self) -> date:
        """Return the last day on which this batch may be handed out."""
        if self.date_type == "use-by":
            return self.expiry - USE_BY_MARGIN
        grace = BEST_BEFORE_GRACE.get(self.category, 0)
        return self.expiry + timedelta(days=grace)

    def is_issuable(self, today: date) -> bool:
        """Return True if the batch has stock and is still in date."""
        return self.quantity > 0 and today <= self.last_issue_date()

    def days_left(self, today: date) -> int:
        """Return days until the last issue date (0 means today)."""
        return (self.last_issue_date() - today).days

    def take(self, quantity: int) -> None:
        """Remove ``quantity`` items, refusing to go below zero."""
        if quantity <= 0:
            raise StockError("Quantity to take must be positive")
        if quantity > self.quantity:
            raise StockError(
                f"Batch {self.batch_id} holds only {self.quantity} "
                f"of {self.item}")
        self.quantity -= quantity

    def to_row(self) -> dict[str, str]:
        """Return the batch as a CSV row."""
        return {
            "batch_id": self.batch_id, "item": self.item,
            "category": self.category, "quantity": str(self.quantity),
            "expiry": self.expiry.isoformat(), "date_type": self.date_type,
            "donor_id": self.donor_id, "received": self.received.isoformat(),
        }

    @classmethod
    def from_row(cls, row: dict[str, str]) -> StockBatch:
        """Build a batch from a CSV row, validating every field."""
        return cls(row["batch_id"], row["item"], row["category"],
                   parse_count(row["quantity"]), parse_date(row["expiry"]),
                   row["date_type"], row["donor_id"],
                   parse_date(row["received"]))


@dataclass
class Household:
    """A registered household, known only by a reference code and size."""

    ref: str
    size: int
    excluded: frozenset[str] = frozenset()
    last_collected: date | None = None

    def __post_init__(self) -> None:
        """Validate size and excluded categories."""
        if not 1 <= self.size <= MAX_HOUSEHOLD_SIZE:
            raise ValidationError(
                f"Household size must be between 1 and {MAX_HOUSEHOLD_SIZE}")
        self.excluded = frozenset(self.excluded)
        for category in self.excluded:
            check_choice(category, CATEGORIES, "excluded category")

    def parcel_plan(self) -> dict[str, int]:
        """Return the items per category this household should receive."""
        people = min(self.size, PARCEL_SIZE_CAP)
        return {category: per_person * people
                for category, per_person in PARCEL_TEMPLATE.items()
                if category not in self.excluded}

    def next_collection(self) -> date | None:
        """Return the first day of the next allowed collection, if any."""
        if self.last_collected is None:
            return None
        return self.last_collected + COLLECTION_INTERVAL

    def can_collect(self, today: date) -> bool:
        """Return True if a week has passed since the last collection."""
        allowed_from = self.next_collection()
        return allowed_from is None or today >= allowed_from

    def record_collection(self, on: date) -> None:
        """Mark a parcel as collected, enforcing the weekly limit."""
        if not self.can_collect(on):
            raise CollectionLimitError(
                f"Household {self.ref} collected on {self.last_collected}; "
                f"next collection from {self.next_collection()}")
        self.last_collected = on

    def to_row(self) -> dict[str, str]:
        """Return the household as a CSV row."""
        return {"ref": self.ref, "size": str(self.size),
                "excluded": ";".join(sorted(self.excluded)),
                "last_collected": iso_or_blank(self.last_collected)}

    @classmethod
    def from_row(cls, row: dict[str, str]) -> Household:
        """Build a household from a CSV row."""
        excluded = frozenset(filter(None, row["excluded"].split(";")))
        return cls(row["ref"], parse_count(row["size"], "size"), excluded,
                   parse_optional_date(row["last_collected"]))


@dataclass
class Donor:
    """A business or person who gives food, with a running total."""

    donor_id: str
    name: str
    kind: str
    items_donated: int = 0
    last_donation: date | None = None

    def __post_init__(self) -> None:
        """Validate the donor's name, kind and total."""
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError("Donor name cannot be empty")
        check_choice(self.kind, DONOR_KINDS, "donor kind")
        if self.items_donated < 0:
            raise ValidationError("Items donated cannot be negative")

    def record_donation(self, quantity: int, on: date) -> None:
        """Add a donation to the running total and update the last date."""
        if quantity <= 0:
            raise ValidationError("Donated quantity must be positive")
        self.items_donated += quantity
        if self.last_donation is None or on > self.last_donation:
            self.last_donation = on

    def days_since_donation(self, today: date) -> int | None:
        """Return days since the last donation, or None if there is none."""
        if self.last_donation is None:
            return None
        return (today - self.last_donation).days

    def is_lapsed(self, today: date, after_days: int = 30) -> bool:
        """Return True if a past donor has gone quiet for too long."""
        gap = self.days_since_donation(today)
        return gap is not None and gap > after_days

    def to_row(self) -> dict[str, str]:
        """Return the donor as a CSV row."""
        return {"donor_id": self.donor_id, "name": self.name,
                "kind": self.kind, "items_donated": str(self.items_donated),
                "last_donation": iso_or_blank(self.last_donation)}

    @classmethod
    def from_row(cls, row: dict[str, str]) -> Donor:
        """Build a donor from a CSV row."""
        return cls(row["donor_id"], row["name"], row["kind"],
                   parse_count(row["items_donated"], "items_donated"),
                   parse_optional_date(row["last_donation"]))


class ParcelLine(NamedTuple):
    """One line of a parcel: how many items came from which batch."""

    batch_id: str
    item: str
    category: str
    quantity: int


class WasteRecord(NamedTuple):
    """Stock written off because it passed its last issue date."""

    batch_id: str
    item: str
    category: str
    quantity: int
    written_off: date


@dataclass
class Parcel:
    """A weekly food parcel for one household."""

    parcel_id: str
    household_ref: str
    issued_on: date
    lines: list[ParcelLine] = field(default_factory=list)
    shortfall: dict[str, int] = field(default_factory=dict)

    def add_line(self, batch: StockBatch, quantity: int) -> None:
        """Add ``quantity`` items from ``batch`` to the parcel."""
        if quantity <= 0:
            raise ValidationError("A parcel line needs a positive quantity")
        self.lines.append(
            ParcelLine(batch.batch_id, batch.item, batch.category, quantity))

    def total_items(self) -> int:
        """Return the number of items in the parcel."""
        return sum(line.quantity for line in self.lines)

    def items_by_category(self) -> dict[str, int]:
        """Return the number of items per category."""
        totals: dict[str, int] = {}
        for line in self.lines:
            category = line.category
            totals[category] = totals.get(category, 0) + line.quantity
        return totals

    def is_complete(self) -> bool:
        """Return True if every category was filled in full."""
        return not self.shortfall

    def to_row(self) -> dict[str, str]:
        """Return the parcel header as a CSV row."""
        short = ";".join(f"{cat}:{n}" for cat, n in self.shortfall.items())
        return {"parcel_id": self.parcel_id,
                "household_ref": self.household_ref,
                "issued_on": self.issued_on.isoformat(), "shortfall": short}

    def line_rows(self) -> list[dict[str, str]]:
        """Return each parcel line as a CSV row."""
        return [{"parcel_id": self.parcel_id, "batch_id": line.batch_id,
                 "item": line.item, "category": line.category,
                 "quantity": str(line.quantity)} for line in self.lines]

    @classmethod
    def from_rows(cls, row: dict[str, str],
                  line_rows: list[dict[str, str]]) -> Parcel:
        """Rebuild a parcel from its header row and its line rows."""
        shortfall = {}
        for part in filter(None, row["shortfall"].split(";")):
            category, _, amount = part.partition(":")
            category = check_choice(category, CATEGORIES, "category")
            shortfall[category] = parse_count(amount, "shortfall")
        lines = [ParcelLine(r["batch_id"], r["item"], r["category"],
                            parse_count(r["quantity"])) for r in line_rows]
        return cls(row["parcel_id"], row["household_ref"],
                   parse_date(row["issued_on"]), lines, shortfall)
