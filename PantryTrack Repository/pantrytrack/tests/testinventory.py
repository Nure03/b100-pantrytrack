"""Tests for FEFO allocation and housekeeping in pantrytrack.inventory."""

import unittest

from pantrytrack.errors import NotFoundError, ValidationError
from pantrytrack.inventory import Inventory
from tests.helpers import TODAY, make_batch


class InventoryTests(unittest.TestCase):
    """Allocation order, shortfalls and removal of old stock."""

    def setUp(self):
        # Added out of date order on purpose: FEFO must sort them.
        self.late = make_batch("B0001", "dairy", 4, expiry_in=8)
        self.early = make_batch("B0002", "dairy", 3, expiry_in=2)
        self.expired = make_batch("B0003", "dairy", 5, expiry_in=0)
        self.inventory = Inventory([self.late, self.early, self.expired])

    def test_allocate_takes_first_expiring_batch_first(self):
        picks, missing = self.inventory.allocate("dairy", 2, TODAY)
        self.assertEqual(picks, [(self.early, 2)])
        self.assertEqual(missing, 0)

    def test_allocate_spans_batches_and_reports_shortfall(self):
        picks, missing = self.inventory.allocate("dairy", 10, TODAY)
        self.assertEqual(picks, [(self.early, 3), (self.late, 4)])
        self.assertEqual(missing, 3)

    def test_allocate_never_uses_out_of_date_stock(self):
        picks, _ = self.inventory.allocate("dairy", 20, TODAY)
        self.assertNotIn(self.expired, [batch for batch, _ in picks])

    def test_allocate_does_not_change_stock(self):
        self.inventory.allocate("dairy", 5, TODAY)
        self.assertEqual((self.early.quantity, self.late.quantity), (3, 4))

    def test_unknown_category_gives_full_shortfall(self):
        self.assertEqual(self.inventory.allocate("meat", 4, TODAY), ([], 4))

    def test_expiring_within_sorted_by_days_left(self):
        soon = self.inventory.expiring_within(7, TODAY)
        self.assertEqual(soon, [self.early, self.late])
        self.assertEqual(self.inventory.expiring_within(1, TODAY),
                         [self.early])

    def test_remove_unusable_only_removes_out_of_date_stock(self):
        self.assertEqual(self.inventory.remove_unusable(TODAY),
                         [self.expired])
        self.assertEqual(len(self.inventory), 2)

    def test_totals_ignore_out_of_date_stock(self):
        self.assertEqual(self.inventory.totals_by_category(TODAY)["dairy"],
                         7)

    def test_prune_empty_drops_finished_batches(self):
        self.early.take(3)
        self.assertEqual(self.inventory.prune_empty(), 1)
        with self.assertRaises(NotFoundError):
            self.inventory.get("B0002")

    def test_available_is_zero_for_missing_or_old_batches(self):
        self.assertEqual(self.inventory.available("B0002", TODAY), 3)
        self.assertEqual(self.inventory.available("B0003", TODAY), 0)
        self.assertEqual(self.inventory.available("B9999", TODAY), 0)

    def test_duplicate_batch_id_rejected(self):
        with self.assertRaises(ValidationError):
            self.inventory.add(make_batch("B0001"))


if __name__ == "__main__":
    unittest.main()
