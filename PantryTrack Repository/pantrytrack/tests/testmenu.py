"""Tests that drive pantrytrack.menu with scripted answers."""

import tempfile
import unittest
from pathlib import Path

from pantrytrack.menu import Menu, format_table
from pantrytrack.storage import DataStore
from tests.helpers import TODAY, days, stocked_bank


class MenuTests(unittest.TestCase):
    """The menu should guide the volunteer and never crash on bad input."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.store = DataStore(Path(self._temp.name))
        self.bank = stocked_bank()

    def tearDown(self):
        self._temp.cleanup()

    def run_menu(self, answers: list[str], today=TODAY) -> str:
        """Run the menu with scripted answers and return all output."""
        replies = iter(answers)
        output: list[str] = []

        def fake_input(prompt: str) -> str:
            output.append(prompt)
            try:
                return next(replies)
            except StopIteration:   # no answers left: behave like Ctrl+D
                raise EOFError from None

        Menu(self.bank, self.store, today, fake_input, output.append).run()
        return "\n".join(output)

    def test_register_household_through_menu(self):
        output = self.run_menu(["2", "3", "meat", "0"])
        self.assertIn("Registered H003 (3 people)", output)
        self.assertEqual(self.bank.household("H003").excluded, {"meat"})

    def test_bad_answers_are_asked_again(self):
        output = self.run_menu(["7x", "2", "abc", "99", "2", "fish", "", "0"])
        self.assertIn("Please type one of the numbers shown.", output)
        self.assertIn("Enter a whole number from 1 to 15", output)
        self.assertIn("Unknown category: fish", output)
        self.assertEqual(self.bank.household("H003").size, 2)

    def test_parcel_issued_after_confirmation(self):
        output = self.run_menu(["3", "H001", "y", "0"])
        self.assertIn("Parcel P0001 recorded for H001.", output)
        self.assertEqual(self.bank.household("H001").last_collected, TODAY)

    def test_rule_breach_is_shown_not_crashed(self):
        output = self.run_menu(["3", "H001", "y", "3", "H001", "0"])
        self.assertIn("Error: Household H001 collected on 2027-01-11", output)

    def test_donation_from_a_new_donor(self):
        output = self.run_menu(["1", "N", "Rye Bakery", "bakery", "Rye loaf",
                                "bakery", "8", "best-before", "2027-01-13",
                                "0"])
        self.assertIn("Added donor D002.", output)
        self.assertIn("Stored B0007: 8 x Rye loaf, may be issued until "
                      "2027-01-13.", output)

    def test_write_off_after_confirmation(self):
        output = self.run_menu(["6", "y", "0"], today=days(3))
        self.assertIn("Written off 12 items.", output)
        self.assertEqual(len(self.bank.waste), 2)

    def test_overview_alerts_reports_and_backup(self):
        output = self.run_menu(["4", "5", "", "6", "7", "1", "y", "7", "2",
                                "", "", "n", "9", "0"])
        self.assertIn("due in 3 days", output)
        self.assertIn("No stock is past its last issue date.", output)
        self.assertIn("donor-summary-2027-01-11.csv", output)
        self.assertIn("waste rate (%)", output)
        self.assertIn("Backup written to", output)

    def test_closed_input_still_saves(self):
        output = self.run_menu(["2", "4"])    # input ends mid-question
        self.assertIn("Input closed.", output)
        self.assertTrue((self.store.folder / "households.csv").exists())

    def test_format_table_aligns_columns(self):
        rows = [{"id": "B1", "qty": 5}, {"id": "B10", "qty": 12}]
        table = format_table(rows)
        self.assertEqual(table.splitlines(),
                         ["id   qty", "---  ---", "B1   5", "B10  12"])


if __name__ == "__main__":
    unittest.main()
