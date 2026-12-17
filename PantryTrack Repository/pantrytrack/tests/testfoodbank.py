"""Tests for day-to-day operations in pantrytrack.foodbank."""

import unittest

from pantrytrack.errors import (CollectionLimitError, NotFoundError,
                                StockError, ValidationError)
from pantrytrack.foodbank import FoodBank
from tests.helpers import TODAY, days, stocked_bank


class DonationTests(unittest.TestCase):
    """Booking donations into stock."""

    def setUp(self):
        self.bank = stocked_bank()

    def test_donation_credits_donor_and_gets_next_id(self):
        batch = self.bank.receive_donation("d001", "Rice 1 kg", "dry", 5,
                                           days(300), "best-before", TODAY)
        self.assertEqual(batch.batch_id, "B0007")
        self.assertEqual(self.bank.donor("D001").items_donated, 100)

    def test_out_of_date_or_empty_donation_refused(self):
        with self.assertRaises(ValidationError):
            self.bank.receive_donation("D001", "Milk", "dairy", 5, TODAY,
                                       "use-by", TODAY)
        with self.assertRaises(ValidationError):
            self.bank.receive_donation("D001", "Milk", "dairy", 0, days(5),
                                       "use-by", TODAY)
        self.assertEqual(len(self.bank.inventory), 6)

    def test_unknown_donor_refused(self):
        with self.assertRaises(NotFoundError):
            self.bank.receive_donation("D999", "Milk", "dairy", 5, days(5),
                                       "use-by", TODAY)

    def test_batch_ids_are_never_reused(self):
        bank = FoodBank("Small Pantry")
        bank.add_donor("Market", "supermarket")
        bank.register_household(1)
        bank.receive_donation("D001", "Chicken", "meat", 1, days(4),
                              "use-by", TODAY)
        bank.issue_parcel(bank.plan_parcel("H001", TODAY), TODAY)
        self.assertEqual(len(bank.inventory), 0)   # B0001 was pruned
        batch = bank.receive_donation("D001", "Milk", "dairy", 2, days(4),
                                      "use-by", TODAY)
        self.assertEqual(batch.batch_id, "B0002")


class ParcelTests(unittest.TestCase):
    """Planning and issuing weekly parcels."""

    def setUp(self):
        self.bank = stocked_bank()

    def test_planning_does_not_touch_stock(self):
        before = [b.quantity for b in self.bank.inventory.batches()]
        self.bank.plan_parcel("H001", TODAY)
        after = [b.quantity for b in self.bank.inventory.batches()]
        self.assertEqual(before, after)

    def test_plan_respects_exclusions_and_reports_shortfall(self):
        parcel = self.bank.plan_parcel("h002", TODAY)
        self.assertNotIn("meat", parcel.items_by_category())
        self.assertEqual(parcel.items_by_category()["dairy"], 3)
        self.assertEqual(parcel.shortfall, {})
        big = self.bank.register_household(6)
        self.assertEqual(self.bank.plan_parcel(big.ref, TODAY).shortfall,
                         {"dairy": 3, "meat": 4})

    def test_issue_takes_stock_and_records_collection(self):
        parcel = self.bank.plan_parcel("H001", TODAY)
        self.bank.issue_parcel(parcel, TODAY)
        self.assertEqual(parcel.total_items(), 18)
        self.assertEqual(self.bank.inventory.totals_by_category(TODAY)
                         ["produce"], 16)
        self.assertEqual(self.bank.household("H001").last_collected, TODAY)
        self.assertEqual(self.bank.parcels, [parcel])

    def test_second_collection_in_same_week_refused(self):
        self.bank.issue_parcel(self.bank.plan_parcel("H001", TODAY), TODAY)
        with self.assertRaises(CollectionLimitError):
            self.bank.plan_parcel("H001", days(6))
        self.bank.plan_parcel("H001", days(7))

    def test_stale_plan_is_refused_and_changes_nothing(self):
        first = self.bank.plan_parcel("H001", TODAY)
        self.bank.issue_parcel(self.bank.plan_parcel("H002", TODAY), TODAY)
        before = [b.quantity for b in self.bank.inventory.batches()]
        with self.assertRaises(StockError):
            self.bank.issue_parcel(first, TODAY)
        after = [b.quantity for b in self.bank.inventory.batches()]
        self.assertEqual(before, after)
        self.assertIsNone(self.bank.household("H001").last_collected)

    def test_empty_parcel_cannot_be_issued(self):
        self.bank.write_off_expired(days(400))
        parcel = self.bank.plan_parcel("H001", days(400))
        with self.assertRaises(StockError):
            self.bank.issue_parcel(parcel, days(400))

    def test_unknown_household_refused(self):
        with self.assertRaises(NotFoundError):
            self.bank.plan_parcel("H404", TODAY)


class ReportTests(unittest.TestCase):
    """Write-offs and the figures shown in reports."""

    def setUp(self):
        self.bank = stocked_bank()

    def test_write_off_moves_old_stock_to_waste(self):
        records = self.bank.write_off_expired(days(3))
        self.assertEqual({r.category for r in records}, {"bakery", "meat"})
        self.assertEqual(sum(r.quantity for r in records), 12)
        self.assertEqual(len(self.bank.inventory), 4)

    def test_waste_rate_in_activity_report(self):
        self.bank.issue_parcel(self.bank.plan_parcel("H001", TODAY), TODAY)
        self.bank.write_off_expired(days(3))
        report = {row["measure"]: row["value"] for row in
                  self.bank.activity_report(TODAY, days(3))}
        self.assertEqual(report["items issued"], 18)
        self.assertEqual(report["items written off"], 8)
        self.assertEqual(report["waste rate (%)"], 30.8)

    def test_activity_report_rejects_reversed_period(self):
        with self.assertRaises(ValidationError):
            self.bank.activity_report(TODAY, days(-1))

    def test_donor_report_flags_new_and_lapsed_donors(self):
        self.bank.add_donor("Quiet Farm", "farm")
        statuses = {row["donor_id"]: row["status"]
                    for row in self.bank.donor_report(days(40))}
        self.assertEqual(statuses, {"D001": "lapsed", "D002": "new"})


if __name__ == "__main__":
    unittest.main()
