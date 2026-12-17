"""PantryTrack: stock and parcel management for a community food bank.

Modules
-------
errors     exception classes raised on purpose
models     StockBatch, Household, Donor and Parcel, with the food rules
inventory  Inventory, which holds batches and allocates them by FEFO
foodbank   FoodBank, which coordinates the day-to-day operations
storage    DataStore, which reads and writes the CSV files
menu       Menu, the text interface used by volunteers
"""

__version__ = "1.0.0"
