"""Compare FEFO with FIFO allocation on the same simulated six weeks.

Each seed produces one stream of donations and collections. The stream is
run twice: once with PantryTrack's FEFO inventory and once with an
inventory that hands out the oldest delivery first (FIFO). Everything else
is identical, so any difference in waste comes from the allocation rule.

Usage (from the repository root):
    python -m tools.fefofifo [--runs 30]
"""

from __future__ import annotations

import argparse
import statistics
from datetime import date

from pantrytrack.inventory import Inventory
from pantrytrack.models import StockBatch
from tools.makesample import END, START, simulate


class FifoInventory(Inventory):
    """An inventory that allocates by delivery date instead of expiry."""

    def usable(self, category: str, today: date) -> list[StockBatch]:
        """Return issuable batches of a category, oldest delivery first."""
        found = [b for b in self.batches()
                 if b.category == category and b.is_issuable(today)]
        return sorted(found, key=lambda b: (b.received, b.batch_id))


def measure(seed: int, inventory: Inventory) -> dict[str, float]:
    """Simulate one seed and return the activity figures."""
    bank = simulate(seed, inventory)
    rows = bank.activity_report(START, END)
    return {row["measure"]: row["value"] for row in rows}


def main() -> None:
    """Run both rules over many seeds and print the averages."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=30)
    runs = parser.parse_args().runs
    results = {"FEFO": [], "FIFO": []}
    for seed in range(1, runs + 1):
        results["FEFO"].append(measure(seed, Inventory()))
        results["FIFO"].append(measure(seed, FifoInventory()))
    print(f"{'rule':5} {'issued':>7} {'wasted':>7} {'waste %':>8} "
          f"{'sd':>5}")
    for rule, rule_runs in results.items():
        issued = statistics.mean(r["items issued"] for r in rule_runs)
        wasted = statistics.mean(r["items written off"] for r in rule_runs)
        rates = [r["waste rate (%)"] for r in rule_runs]
        print(f"{rule:5} {issued:7.0f} {wasted:7.0f} "
              f"{statistics.mean(rates):8.1f} {statistics.stdev(rates):5.1f}")
    better = sum(f["items written off"] < g["items written off"]
                 for f, g in zip(results["FEFO"], results["FIFO"]))
    print(f"FEFO wasted less food in {better} of {runs} runs")


if __name__ == "__main__":
    main()
