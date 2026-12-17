"""Generate the sample data by simulating six weeks at Kiez Pantry.

The simulation drives the real FoodBank class: donations arrive on Monday,
Wednesday and Friday, and each household collects on its own weekday. A
fixed random seed makes the output identical on every run.

Usage (from the repository root):
    python -m tools.makesample [--data FOLDER]
"""

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta

from pantrytrack.errors import PantryError
from pantrytrack.foodbank import FoodBank
from pantrytrack.inventory import Inventory
from pantrytrack.storage import DataStore

START, END = date(2026, 11, 30), date(2027, 1, 8)
OPEN_DAYS = (0, 2, 4)   # Monday, Wednesday, Friday

# item, date label, shortest and longest days to the date on arrival
CATALOGUE = {
    "produce": [("Apples 1 kg", "best-before", 7, 14),
                ("Carrots 1 kg", "best-before", 5, 10),
                ("Potatoes 2 kg", "best-before", 10, 20),
                ("Bananas", "best-before", 3, 6),
                ("Onions 1 kg", "best-before", 14, 21)],
    "bakery": [("Wholemeal loaf", "best-before", 2, 4),
               ("Bread rolls 6 pack", "best-before", 1, 3)],
    "dairy": [("Milk 1 L", "use-by", 4, 8),
              ("Natural yoghurt 500 g", "use-by", 5, 10),
              ("Cheddar 200 g", "use-by", 14, 30)],
    "meat": [("Chicken thighs 500 g", "use-by", 3, 6),
             ("Beef mince 500 g", "use-by", 2, 5)],
    "dry": [("Pasta 500 g", "best-before", -12, 300),
            ("Rice 1 kg", "best-before", 60, 400),
            ("Porridge oats 500 g", "best-before", 30, 300),
            ("Red lentils 500 g", "best-before", 60, 400)],
    "tinned": [("Chopped tomatoes 400 g", "best-before", -15, 600),
               ("Chickpeas 400 g", "best-before", 30, 600),
               ("Vegetable soup 400 g", "best-before", -20, 500),
               ("Baked beans 415 g", "best-before", 30, 600)],
}

# name, kind, categories given, batch size range, batches per open day,
# last day of donating (None means still active)
DONORS = [
    ("Neighbourhood Supermarket", "supermarket",
     ("dairy", "meat", "produce", "dry", "tinned"), (8, 20), 5, None),
    ("Corner Bakery", "bakery", ("bakery",), (14, 30), 1, None),
    ("Havel Valley Farm", "farm", ("produce",), (15, 35), 1, None),
    ("Private donations", "individual", ("dry", "tinned"), (4, 14), 3, None),
    ("Market Hall Grocer", "supermarket", ("produce", "dairy"), (8, 16), 5,
     date(2026, 12, 4)),
]

# size, excluded categories, collection weekday
HOUSEHOLDS = [
    (2, (), 0), (4, ("meat",), 0), (3, (), 4), (1, (), 2), (5, (), 2),
    (6, (), 0), (2, ("dairy",), 4), (3, ("meat",), 2), (4, (), 4),
    (1, (), 0), (2, (), 2), (7, (), 4), (3, ("meat", "dairy"), 0),
    (2, (), 4),
]


def donate(bank: FoodBank, rng: random.Random, donor_id: str, day: date,
           categories: tuple[str, ...], sizes: tuple[int, int]) -> None:
    """Book one random batch from a donor; skip it if already too old."""
    category = rng.choice(categories)
    options = CATALOGUE[category]
    item, label, low, high = options[rng.randrange(len(options))]
    expiry = day + timedelta(days=rng.randint(low, high))
    quantity = rng.randint(*sizes)
    try:
        bank.receive_donation(donor_id, item, category, quantity, expiry,
                              label, day)
    except PantryError:
        pass   # the pantry refuses food it could not hand out


def simulate(seed: int = 2026, inventory: Inventory | None = None
             ) -> FoodBank:
    """Run the six weeks and return the food bank as it stands on 8 Jan."""
    rng = random.Random(seed)
    bank = FoodBank("Kiez Pantry", inventory)
    for name, kind, *_ in DONORS:
        bank.add_donor(name, kind)
    for size, excluded, _ in HOUSEHOLDS:
        bank.register_household(size, excluded)
    day = START
    while day <= END:
        if day.weekday() in OPEN_DAYS:
            run_open_day(bank, rng, day)
        day += timedelta(days=1)
    return bank


def run_open_day(bank: FoodBank, rng: random.Random, day: date) -> None:
    """Write off old stock, take in donations, then serve the households."""
    bank.write_off_expired(day)
    for index, (_, kind, categories, sizes, batches, until) in enumerate(
            DONORS, start=1):
        if (until and day > until) or (kind == "farm" and day.weekday() == 4):
            continue
        for _ in range(batches):
            donate(bank, rng, f"D{index:03d}", day, categories, sizes)
    for index, (_, _, weekday) in enumerate(HOUSEHOLDS, start=1):
        ref = f"H{index:03d}"
        missed = ref == "H014" and day == date(2027, 1, 4)
        if weekday != day.weekday() or missed:
            continue   # H014 missed one week on purpose
        parcel = bank.plan_parcel(ref, day)
        if parcel.lines:
            bank.issue_parcel(parcel, day)


def friday_afternoon(bank: FoodBank) -> None:
    """Add the late deliveries of 8 January used in the demonstration."""
    day = END
    late = [("D001", "Natural yoghurt 500 g", "dairy", 9, 3, "use-by"),
            ("D004", "Vegetable soup 400 g", "tinned", 6, -29, "best-before"),
            ("D001", "Pasta 500 g", "dry", 14, -11, "best-before"),
            ("D001", "Chicken thighs 500 g", "meat", 4, 4, "use-by"),
            ("D002", "Wholemeal loaf", "bakery", 12, 3, "best-before")]
    for donor_id, item, category, quantity, offset, label in late:
        bank.receive_donation(donor_id, item, category, quantity,
                              day + timedelta(days=offset), label, day)


def main() -> None:
    """Write the simulated data set to the chosen folder."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", default="data")
    args = parser.parse_args()
    bank = simulate()
    friday_afternoon(bank)
    DataStore(args.data).save(bank)
    print(f"Wrote {len(bank.parcels)} parcels and {len(bank.inventory)} "
          f"batches to {args.data}")


if __name__ == "__main__":
    main()
