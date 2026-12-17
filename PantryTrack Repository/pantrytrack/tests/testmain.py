"""Tests for the command-line entry point in main.py."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import main


class MainTests(unittest.TestCase):
    """Start-up options and start-up failures."""

    def test_date_option_must_be_iso(self):
        with redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as caught:
                main.build_parser().parse_args(["--date", "11/01/2027"])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("not a date in the form YYYY-MM-DD", err.getvalue())

    def test_corrupt_data_stops_start_up_cleanly(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "households.csv").write_text(
                "ref,size,excluded,last_collected\nH001,many,,\n",
                encoding="utf-8")
            with redirect_stderr(io.StringIO()) as err:
                code = main.main(["--data", folder])
        self.assertEqual(code, 1)
        self.assertIn("households.csv, line 2: size must be a whole number",
                      err.getvalue())


if __name__ == "__main__":
    unittest.main()
