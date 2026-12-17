# PantryTrack

Stock and parcel management for a small community food bank.

## Purpose

PantryTrack is a command-line program for the volunteers of **Kiez Pantry**, a fictional neighbourhood food bank that collects surplus food from shops, bakeries and private donors and hands it out as weekly parcels to registered households. It replaces a paper stock list and a shared spreadsheet. The program keeps every donation as a dated stock batch, builds each household's parcel from the food that must leave the shelf first, stops a household collecting twice in one week, and reports how much food was handed out, how much was wasted and which categories ran short.

## Requirements

* Python 3.10 or later (tested on 3.11, 3.12 and 3.13)
* No third-party packages: only the standard library is used (`csv`, `dataclasses`, `datetime`, `pathlib`, `argparse`, `unittest`)

## Installation

```bash
git clone https://github.com/<your-username>/pantrytrack.git
cd pantrytrack
```

There is nothing else to install.

## Running the program

```bash
python main.py --date 2027-01-11
```

| Option | Meaning | Default |
|---|---|---|
| `--data FOLDER` | Folder that holds the CSV data files | `data` |
| `--date YYYY-MM-DD` | Run as if today were this date | today's date |

The sample data describes the six weeks up to Friday 8 January 2027, so start the program with `--date 2027-01-11` (the following Monday) to reproduce the examples below. Without `--date` the program uses the real date, and most of the sample food will already be out of date.

## Example usage

Preparing a parcel for household H006 (six people):

```text
Choose an option: 3
Household reference, e.g. H004: h006
batch  item                    category  qty  note
-----  ----------------------  --------  ---  -----------------------
B0138  Potatoes 2 kg           produce   12
B0194  Wholemeal loaf          bakery    6
B0185  Milk 1 L                dairy     6
B0193  Chicken thighs 500 g    meat      4
B0192  Pasta 500 g             dry       12   past best-before: check
B0184  Chopped tomatoes 400 g  tinned    3
B0164  Vegetable soup 400 g    tinned    9
Total: 52 items
Short today: meat 2
Hand over this parcel? (y/n): y
Parcel P0085 recorded for H006.
```

A household that already collected this week is refused with a clear message:

```text
Choose an option: 3
Household reference, e.g. H004: H003
Error: Household H003 collected on 2027-01-08; next collection from 2027-01-15
```

Bad answers are asked again rather than crashing the program:

```text
People in the household: four
  Enter a whole number from 1 to 15. Please try again.
```

## Key features

* **Receive a donation** (option 1): records item, category, quantity and the date on the label (use-by or best-before), and credits the donor. New donors can be added on the spot. Food that is already too old to hand out is refused.
* **Register a household** (option 2): households are stored by reference code and size only, plus any categories they cannot accept (for example `meat`). No names or addresses are kept.
* **Prepare a parcel** (option 3): the parcel size follows the household size (capped at six people). Items are chosen **First Expired, First Out**, so the batch that must leave soonest is used first. Shortfalls are shown and recorded. Nothing changes until the volunteer confirms.
* **Date rules**: use-by food is handed out no later than the day before its date. Best-before dry and tinned goods may be handed out for 30 days after the date, with a reminder to check them; other best-before food stops on its date.
* **One parcel per week**: a second collection within seven days is refused.
* **Stock overview and expiry alerts** (options 4 and 5): items per category and the batches that must go within a chosen number of days.
* **Write off expired stock** (option 6): moves out-of-date stock into a waste log.
* **Reports** (option 7): donor summary (flags donors who have gone quiet for over 30 days) and an activity report for any period (parcels, households served, items issued, items wasted, waste rate and shortfalls). Both can be exported to CSV.
* **Safe saving** (options 8, 9 and 0): files are written through a temporary file so a crash cannot leave half a file, and the data folder can be backed up with a time stamp. A corrupt row stops the program at start-up with the file name and line number instead of being silently dropped.

## Files

```text
pantrytrack/
  main.py                  entry point and command-line options
  pantrytrack/
    __init__.py            package description and version
    errors.py              PantryError and its subclasses
    models.py              StockBatch, Household, Donor, Parcel, ParcelLine, WasteRecord
    inventory.py           Inventory: stores batches, FEFO allocation, write-off
    foodbank.py            FoodBank: donations, parcels, write-offs, reports
    storage.py             DataStore: CSV loading and saving, backups, exports
    menu.py                Menu: the text interface
  data/
    donors.csv             five sample donors
    households.csv         fourteen sample households
    stock.csv              stock on hand on 8 January 2027
    parcels.csv            84 parcels issued since 30 November 2026
    parcel-lines.csv       the items inside each parcel
    waste.csv              stock written off since 30 November 2026
  tools/
    makesample.py          rebuilds the sample data by simulating six weeks
    fefofifo.py            compares FEFO with FIFO allocation on the simulation
  tests/
    helpers.py             shared test data
    testmodels.py          date rules, parcel sizes, weekly limit, CSV rows
    testinventory.py       FEFO allocation and write-off
    testfoodbank.py        donations, parcels, all-or-nothing issuing, reports
    teststorage.py         saving, loading, bad files, backups, exports
    testmenu.py            the menu driven by scripted answers
    testmain.py            command-line options and start-up errors
```

## Data files

All files are UTF-8 CSV with a header row and ISO dates (YYYY-MM-DD). They can be opened in any spreadsheet program, but edit them with care: the program checks every row when it starts and will name the file and line of any value it cannot read.

The sample data is invented for demonstration. It was produced by running the program's own functions over a simulated six weeks of donations and collections, and it can be rebuilt exactly (fixed random seed) with:

```bash
python -m tools.makesample
```

## Why FEFO?

`tools/fefofifo.py` runs the same simulated six weeks twice for each of 30 random seeds: once with PantryTrack's First Expired, First Out allocation and once with an inventory that hands out the oldest delivery first (FIFO).

```bash
python -m tools.fefofifo --runs 30
```

```text
rule   issued  wasted  waste %    sd
FEFO     2118     296     12.2   2.2
FIFO     2109     370     14.9   2.2
FEFO wasted less food in 30 of 30 runs
```

## Running the tests

```bash
python -m unittest -v
```

The 63 tests use only `unittest` and a fixed date, so they give the same result on any day. Style can be checked with `flake8` if it is installed (`pip install flake8`, then `flake8 .`).

## Limitations

PantryTrack is designed for one volunteer at one computer. Two people running it on the same data folder at once could overwrite each other's changes. The next step would be an SQLite database, which handles concurrent access and would also make the reports faster as the history grows.
