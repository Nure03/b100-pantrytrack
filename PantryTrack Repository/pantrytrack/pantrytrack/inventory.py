"""The Inventory class: every stock batch, with FEFO allocation."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from .errors import NotFoundError, ValidationError
from .models import CATEGORIES, StockBatch

Pick = tuple[StockBatch, int]


class Inventory:
    """All stock batches held by the food bank, keyed by batch id."""

    def __init__(self, batches: Iterable[StockBatch] = ()) -> None:
        """Create an inventory, optionally filled with existing batches."""
        self._batches: dict[str, StockBatch] = {}
        for batch in batches:
            self.add(batch)

    def __len__(self) -> int:
        """Return the number of batches held."""
        return len(self._batches)

    def add(self, batch: StockBatch) -> None:
        """Store a new batch; batch ids must be unique."""
        if batch.batch_id in self._batches:
            raise ValidationError(f"Duplicate batch id {batch.batch_id}")
        self._batches[batch.batch_id] = batch

    def get(self, batch_id: str) -> StockBatch:
        """Return the batch with ``batch_id``."""
        try:
            return self._batches[batch_id]
        except KeyError:
            raise NotFoundError(f"No batch with id {batch_id}") from None

    def available(self, batch_id: str, today: date) -> int:
        """Return how many items of a batch can be issued today (0 if gone)."""
        batch = self._batches.get(batch_id)
        return batch.quantity if batch and batch.is_issuable(today) else 0

    def batches(self) -> list[StockBatch]:
        """Return all batches in the order they were added."""
        return list(self._batches.values())

    def usable(self, category: str, today: date) -> list[StockBatch]:
        """Return issuable batches of a category, first to expire first."""
        found = [batch for batch in self._batches.values()
                 if batch.category == category and batch.is_issuable(today)]
        return sorted(found, key=lambda b: (b.last_issue_date(), b.batch_id))

    def allocate(self, category: str, quantity: int,
                 today: date) -> tuple[list[Pick], int]:
        """Choose batches for ``quantity`` items using FEFO.

        First Expired, First Out: the batch with the earliest last issue
        date is used first, so short-dated food leaves the shelf before
        long-dated food of the same kind. Nothing is changed here; the
        method returns the picks and how many items could not be found.
        """
        picks: list[Pick] = []
        remaining = quantity
        for batch in self.usable(category, today):
            if remaining == 0:
                break
            amount = min(batch.quantity, remaining)
            picks.append((batch, amount))
            remaining -= amount
        return picks, remaining

    def expiring_within(self, days: int,
                        today: date) -> list[StockBatch]:
        """Return issuable batches with ``days`` or fewer days left."""
        soon = [batch for batch in self._batches.values()
                if batch.is_issuable(today) and batch.days_left(today) <= days]
        return sorted(soon, key=lambda b: (b.days_left(today), b.batch_id))

    def totals_by_category(self, today: date) -> dict[str, int]:
        """Return issuable items per category, including empty ones."""
        totals = dict.fromkeys(CATEGORIES, 0)
        for batch in self._batches.values():
            if batch.is_issuable(today):
                totals[batch.category] += batch.quantity
        return totals

    def unusable(self, today: date) -> list[StockBatch]:
        """Return batches that still hold stock but are out of date."""
        return [batch for batch in self._batches.values()
                if batch.quantity > 0 and not batch.is_issuable(today)]

    def remove_unusable(self, today: date) -> list[StockBatch]:
        """Remove and return batches past their last issue date."""
        gone = self.unusable(today)
        for batch in gone:
            del self._batches[batch.batch_id]
        return gone

    def prune_empty(self) -> int:
        """Drop batches with nothing left and return how many went."""
        empty = [bid for bid, b in self._batches.items() if b.quantity == 0]
        for batch_id in empty:
            del self._batches[batch_id]
        return len(empty)
