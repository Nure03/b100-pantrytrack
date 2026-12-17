"""Tests for reading and writing CSV files in pantrytrack.storage."""

import tempfile
import unittest
from pathlib import Path

from pantrytrack.errors import DataFileError
from pantrytrack.storage import DataStore
from tests.helpers import TODAY, days, stocked_bank


class DataStoreTests(unittest.TestCase):
    """Saving, loading, error reporting, backups and exports."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)
        self.store = DataStore(self.folder)

    def tearDown(self):
        self._temp.cleanup()

    def test_save_then_load_gives_the_same_records(self):
        bank = stocked_bank()
        parcel = bank.plan_parcel("H002", TODAY)
        bank.issue_parcel(parcel, TODAY)
        bank.write_off_expired(days(3))
        self.store.save(bank)
        loaded = self.store.load("Test Pantry")
        self.assertEqual(loaded.inventory.batches(), bank.inventory.batches())
        self.assertEqual(loaded.households, bank.households)
        self.assertEqual(loaded.donors, bank.donors)
        self.assertEqual(loaded.parcels, bank.parcels)
        self.assertEqual(loaded.waste, bank.waste)

    def test_missing_folder_gives_an_empty_food_bank(self):
        bank = DataStore(self.folder / "new").load("Empty")
        self.assertEqual((len(bank.inventory), len(bank.households)), (0, 0))

    def test_bad_row_reports_file_and_line(self):
        self.store.save(stocked_bank())
        path = self.folder / "stock.csv"
        lines = path.read_text(encoding="utf-8").splitlines()
        lines[2] = lines[2].replace(",10,", ",ten,")
        path.write_text("\n".join(lines), encoding="utf-8")
        with self.assertRaises(DataFileError) as caught:
            self.store.load("Test Pantry")
        self.assertEqual(str(caught.exception), "stock.csv, line 3: "
                         "quantity must be a whole number, not 'ten'")

    def test_missing_column_reported(self):
        (self.folder / "donors.csv").write_text("donor_id,name\nD001,A\n",
                                                encoding="utf-8")
        with self.assertRaisesRegex(DataFileError, "missing column"):
            self.store.load("Test Pantry")

    def test_parcel_line_without_parcel_reported(self):
        self.store.save(stocked_bank())
        (self.folder / "parcel-lines.csv").write_text(
            "parcel_id,batch_id,item,category,quantity\n"
            "P0099,B0001,Milk,dairy,1\n", encoding="utf-8")
        with self.assertRaisesRegex(DataFileError, "P0099"):
            self.store.load("Test Pantry")

    def test_save_leaves_no_temporary_files(self):
        self.store.save(stocked_bank())
        self.assertEqual(list(self.folder.glob("*.tmp")), [])
        self.assertEqual(len(list(self.folder.glob("*.csv"))), 6)

    def test_backup_copies_every_data_file(self):
        self.store.save(stocked_bank())
        target = self.store.backup()
        self.assertEqual(len(list(target.glob("*.csv"))), 6)

    def test_export_report_writes_csv(self):
        rows = stocked_bank().stock_report(TODAY)
        path = self.store.export_report("stock", rows, TODAY)
        self.assertEqual(path.name, "stock-2027-01-11.csv")
        self.assertEqual(len(path.read_text().splitlines()), 7)
        with self.assertRaises(DataFileError):
            self.store.export_report("empty", [], TODAY)


if __name__ == "__main__":
    unittest.main()
