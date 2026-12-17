"""The FoodBank class: the operations a volunteer carries out."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from .errors import (CollectionLimitError, NotFoundError, StockError,
                     ValidationError)
from .inventory import Inventory
from .models import (CATEGORIES, Donor, Household, Parcel, StockBatch,
                     WasteRecord, iso_or_blank)


def next_id(prefix: str, existing: Iterable[str], width: int) -> str:
    """Return the next free id such as B0042 after the highest in use."""
    numbers = [int(value[len(prefix):]) for value in existing
               if value.startswith(prefix) and value[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:0{width}d}"


class FoodBank:
    """Coordinates stock, households, donors and parcels for one site."""

    def __init__(self, name: str, inventory: Inventory | None = None,
                 households: Iterable[Household] = (),
                 donors: Iterable[Donor] = (),
                 parcels: Iterable[Parcel] = (),
                 waste: Iterable[WasteRecord] = ()) -> None:
        """Create a food bank from already-loaded records."""
        self.name = name
        self.inventory = inventory if inventory is not None else Inventory()
        self.households = {h.ref: h for h in households}
        self.donors = {d.donor_id: d for d in donors}
        self.parcels = list(parcels)
        self.waste = list(waste)

    # Look-ups -----------------------------------------------------------

    def household(self, ref: str) -> Household:
        """Return the household with reference ``ref``."""
        try:
            return self.households[ref.strip().upper()]
        except KeyError:
            raise NotFoundError(f"No household with reference {ref}") from None

    def donor(self, donor_id: str) -> Donor:
        """Return the donor with id ``donor_id``."""
        try:
            return self.donors[donor_id.strip().upper()]
        except KeyError:
            raise NotFoundError(f"No donor with id {donor_id}") from None

    # Registration -------------------------------------------------------

    def add_donor(self, name: str, kind: str) -> Donor:
        """Create a donor with the next free id and return it."""
        donor = Donor(next_id("D", self.donors, 3), name, kind)
        self.donors[donor.donor_id] = donor
        return donor

    def register_household(self, size: int,
                           excluded: Iterable[str] = ()) -> Household:
        """Create a household with the next free reference and return it."""
        household = Household(next_id("H", self.households, 3), size,
                              frozenset(excluded))
        self.households[household.ref] = household
        return household

    # Stock in and out ---------------------------------------------------

    def receive_donation(self, donor_id: str, item: str, category: str,
                         quantity: int, expiry: date, date_type: str,
                         today: date) -> StockBatch:
        """Book a donation into stock and credit the donor."""
        donor = self.donor(donor_id)
        if quantity <= 0:
            raise ValidationError("Donated quantity must be positive")
        batch = StockBatch(self._next_batch_id(), item, category, quantity,
                           expiry, date_type, donor.donor_id, today)
        if not batch.is_issuable(today):
            raise ValidationError(
                f"{batch.item} could only be issued until "
                f"{batch.last_issue_date()}; it cannot be accepted")
        self.inventory.add(batch)
        donor.record_donation(quantity, today)
        return batch

    def plan_parcel(self, ref: str, today: date) -> Parcel:
        """Work out a parcel for a household without changing any stock."""
        household = self.household(ref)
        if not household.can_collect(today):
            raise CollectionLimitError(
                f"Household {household.ref} collected on "
                f"{household.last_collected}; next collection from "
                f"{household.next_collection()}")
        parcel = Parcel(next_id("P", (p.parcel_id for p in self.parcels), 4),
                        household.ref, today)
        for category, wanted in household.parcel_plan().items():
            picks, missing = self.inventory.allocate(category, wanted, today)
            for batch, amount in picks:
                parcel.add_line(batch, amount)
            if missing:
                parcel.shortfall[category] = missing
        return parcel

    def issue_parcel(self, parcel: Parcel, today: date) -> None:
        """Hand over a planned parcel: all lines succeed or none do."""
        if not parcel.lines:
            raise StockError("Nothing in stock for this household today")
        household = self.household(parcel.household_ref)
        for line in parcel.lines:
            if self.inventory.available(line.batch_id, today) < line.quantity:
                raise StockError(f"Batch {line.batch_id} changed after the "
                                 "parcel was planned; plan it again")
        household.record_collection(today)
        for line in parcel.lines:
            self.inventory.get(line.batch_id).take(line.quantity)
        self.inventory.prune_empty()
        self.parcels.append(parcel)

    def write_off_expired(self, today: date) -> list[WasteRecord]:
        """Move stock past its last issue date into the waste log."""
        records = [WasteRecord(b.batch_id, b.item, b.category, b.quantity,
                               today)
                   for b in self.inventory.remove_unusable(today)]
        self.waste.extend(records)
        return records

    # Reports --------------------------------------------------------------

    def stock_report(self, today: date, soon: int = 3) -> list[dict]:
        """Return issuable stock per category with short-dated counts."""
        totals = self.inventory.totals_by_category(today)
        rows = []
        for category in CATEGORIES:
            batches = self.inventory.usable(category, today)
            due = sum(b.quantity for b in batches
                      if b.days_left(today) <= soon)
            rows.append({"category": category, "items": totals[category],
                         "batches": len(batches), f"due in {soon} days": due})
        return rows

    def donor_report(self, today: date) -> list[dict]:
        """Return each donor's total and whether they have gone quiet."""
        rows = []
        for donor in sorted(self.donors.values(),
                            key=lambda d: d.items_donated, reverse=True):
            gap = donor.days_since_donation(today)
            status = "lapsed" if donor.is_lapsed(today) else "active"
            rows.append({"donor_id": donor.donor_id, "name": donor.name,
                         "kind": donor.kind, "items": donor.items_donated,
                         "last_donation": iso_or_blank(donor.last_donation),
                         "days_since": "" if gap is None else gap,
                         "status": status if gap is not None else "new"})
        return rows

    def activity_report(self, start: date, end: date) -> list[dict]:
        """Return parcels, shortfalls and waste between two dates."""
        if end < start:
            raise ValidationError("The end date is before the start date")
        parcels = [p for p in self.parcels if start <= p.issued_on <= end]
        issued = sum(p.total_items() for p in parcels)
        wasted = sum(w.quantity for w in self.waste
                     if start <= w.written_off <= end)
        rate = round(100 * wasted / (issued + wasted), 1) if wasted else 0.0
        short: dict[str, int] = {}
        for parcel in parcels:
            for category, amount in parcel.shortfall.items():
                short[category] = short.get(category, 0) + amount
        rows = [
            {"measure": "parcels issued", "value": len(parcels)},
            {"measure": "households served",
             "value": len({p.household_ref for p in parcels})},
            {"measure": "items issued", "value": issued},
            {"measure": "items written off", "value": wasted},
            {"measure": "waste rate (%)", "value": rate},
        ]
        rows += [{"measure": f"shortfall: {category}", "value": amount}
                 for category, amount in sorted(short.items())]
        return rows

    def _next_batch_id(self) -> str:
        """Return a batch id never used before, even by finished batches.

        Empty batches are pruned from the inventory, so the parcel and
        waste history must be checked too; otherwise an id could be reused
        and old parcel lines would point at the wrong food.
        """
        used = [b.batch_id for b in self.inventory.batches()]
        used += [line.batch_id for p in self.parcels for line in p.lines]
        used += [w.batch_id for w in self.waste]
        return next_id("B", used, 4)
