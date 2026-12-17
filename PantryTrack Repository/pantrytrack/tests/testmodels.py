"""Tests for the domain classes in pantrytrack.models."""

import unittest

from pantrytrack.errors import (CollectionLimitError, StockError,
                                ValidationError)
from pantrytrack.models import (Donor, Household, Parcel, StockBatch,
                                parse_date)
from tests.helpers import TODAY, days, make_batch


class StockBatchTests(unittest.TestCase):
    """Date rules, stock movements and validation for StockBatch."""

    def test_use_by_food_leaves_shelf_the_day_before(self):
        batch = make_batch(expiry_in=3, date_type="use-by")
        self.assertEqual(batch.last_issue_date(), days(2))
        self.assertTrue(batch.is_issuable(days(2)))
        self.assertFalse(batch.is_issuable(days(3)))

    def test_best_before_grace_only_for_long_life_food(self):
        pasta = make_batch(category="dry", expiry_in=-10,
                           date_type="best-before")
        bread = make_batch(category="bakery", expiry_in=0,
                           date_type="best-before")
        self.assertEqual(pasta.last_issue_date(), days(20))
        self.assertTrue(pasta.is_issuable(TODAY))
        self.assertEqual(bread.last_issue_date(), TODAY)
        self.assertEqual(bread.days_left(TODAY), 0)

    def test_empty_batch_is_not_issuable(self):
        self.assertFalse(make_batch(quantity=0).is_issuable(TODAY))

    def test_take_reduces_stock_and_refuses_overdraw(self):
        batch = make_batch(quantity=10)
        batch.take(3)
        self.assertEqual(batch.quantity, 7)
        for bad in (8, 0, -1):
            with self.subTest(quantity=bad):
                with self.assertRaises(StockError):
                    batch.take(bad)
        self.assertEqual(batch.quantity, 7)

    def test_invalid_values_are_rejected(self):
        bad_args = [("", "dairy", 1, "use-by"), ("Milk", "sweets", 1,
                    "use-by"), ("Milk", "dairy", -1, "use-by"),
                    ("Milk", "dairy", 1, "sell-by")]
        for item, category, quantity, label in bad_args:
            with self.subTest(item=item, category=category,
                              quantity=quantity, label=label):
                with self.assertRaises(ValidationError):
                    StockBatch("B1", item, category, quantity, TODAY,
                               label, "D001", TODAY)

    def test_csv_row_round_trip(self):
        batch = make_batch()
        self.assertEqual(StockBatch.from_row(batch.to_row()), batch)


class HouseholdTests(unittest.TestCase):
    """Parcel size, exclusions and the weekly collection limit."""

    def test_parcel_scales_with_size_up_to_the_cap(self):
        self.assertEqual(Household("H1", 2).parcel_plan()["produce"], 4)
        self.assertEqual(Household("H2", 9).parcel_plan(),
                         Household("H3", 6).parcel_plan())

    def test_parcel_leaves_out_excluded_categories(self):
        plan = Household("H1", 2, {"meat", "dairy"}).parcel_plan()
        self.assertNotIn("meat", plan)
        self.assertNotIn("dairy", plan)
        self.assertEqual(sum(plan.values()), 14)

    def test_one_collection_per_week(self):
        household = Household("H1", 2)
        self.assertTrue(household.can_collect(TODAY))
        household.record_collection(days(-6))
        self.assertFalse(household.can_collect(TODAY))
        with self.assertRaises(CollectionLimitError):
            household.record_collection(TODAY)
        self.assertTrue(household.can_collect(days(1)))

    def test_invalid_size_or_category_rejected(self):
        for size in (0, 16):
            with self.subTest(size=size):
                with self.assertRaises(ValidationError):
                    Household("H1", size)
        with self.assertRaises(ValidationError):
            Household("H1", 2, {"sweets"})

    def test_csv_row_round_trip(self):
        household = Household("H1", 4, {"meat"}, TODAY)
        self.assertEqual(Household.from_row(household.to_row()), household)
        blank = Household("H2", 1)
        self.assertEqual(Household.from_row(blank.to_row()), blank)


class DonorTests(unittest.TestCase):
    """Running totals and lapsed-donor detection."""

    def test_record_donation_keeps_latest_date(self):
        donor = Donor("D001", "Market", "supermarket")
        donor.record_donation(10, TODAY)
        donor.record_donation(5, days(-3))
        self.assertEqual(donor.items_donated, 15)
        self.assertEqual(donor.last_donation, TODAY)

    def test_lapsed_only_after_thirty_quiet_days(self):
        donor = Donor("D001", "Market", "supermarket", 40, days(-31))
        self.assertTrue(donor.is_lapsed(TODAY))
        self.assertFalse(donor.is_lapsed(days(-1)))
        self.assertFalse(Donor("D002", "New", "farm").is_lapsed(TODAY))

    def test_invalid_donor_rejected(self):
        with self.assertRaises(ValidationError):
            Donor("D001", "Market", "charity shop")
        with self.assertRaises(ValidationError):
            Donor("D001", "  ", "farm")


class ParcelTests(unittest.TestCase):
    """Totals and CSV conversion for Parcel."""

    def setUp(self):
        self.parcel = Parcel("P0001", "H001", TODAY, shortfall={"meat": 2})
        self.parcel.add_line(make_batch("B1", "dairy"), 2)
        self.parcel.add_line(make_batch("B2", "dairy"), 1)
        self.parcel.add_line(make_batch("B3", "dry"), 4)

    def test_totals_by_category(self):
        self.assertEqual(self.parcel.total_items(), 7)
        self.assertEqual(self.parcel.items_by_category(),
                         {"dairy": 3, "dry": 4})
        self.assertFalse(self.parcel.is_complete())

    def test_zero_quantity_line_rejected(self):
        with self.assertRaises(ValidationError):
            self.parcel.add_line(make_batch(), 0)

    def test_csv_rows_round_trip(self):
        rebuilt = Parcel.from_rows(self.parcel.to_row(),
                                   self.parcel.line_rows())
        self.assertEqual(rebuilt, self.parcel)


class ParseDateTests(unittest.TestCase):
    """Date parsing used by the menu and the CSV loader."""

    def test_valid_and_invalid_dates(self):
        self.assertEqual(parse_date(" 2027-01-11 "), TODAY)
        for text in ("11/01/2027", "2027-02-30", ""):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_date(text)


if __name__ == "__main__":
    unittest.main()
