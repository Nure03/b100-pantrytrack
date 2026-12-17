"""Shared test fixtures: a fixed date and small factory functions."""

from datetime import date, timedelta

from pantrytrack.foodbank import FoodBank
from pantrytrack.models import StockBatch

TODAY = date(2027, 1, 11)


def days(n: int) -> date:
    """Return the date ``n`` days after TODAY (negative for before)."""
    return TODAY + timedelta(days=n)


def make_batch(batch_id: str = "B0001", category: str = "dairy",
               quantity: int = 10, expiry_in: int = 5,
               date_type: str = "use-by") -> StockBatch:
    """Return a batch received today that expires ``expiry_in`` days on."""
    return StockBatch(batch_id, f"Test {category}", category, quantity,
                      days(expiry_in), date_type, "D001", TODAY)


def stocked_bank() -> FoodBank:
    """Return a food bank with one donor, two households and some stock."""
    bank = FoodBank("Test Pantry")
    bank.add_donor("Test Market", "supermarket")
    bank.register_household(2)                    # H001
    bank.register_household(3, {"meat"})          # H002
    stock = [("produce", 20, 4, "best-before"), ("bakery", 10, 2,
             "best-before"), ("dairy", 3, 6, "use-by"),
             ("meat", 2, 3, "use-by"), ("dry", 30, 200, "best-before"),
             ("tinned", 30, 300, "best-before")]
    for category, quantity, expiry_in, label in stock:
        bank.receive_donation("D001", f"Test {category}", category,
                              quantity, days(expiry_in), label, TODAY)
    return bank
