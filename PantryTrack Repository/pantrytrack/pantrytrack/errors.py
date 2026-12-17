"""Exceptions raised on purpose by PantryTrack.

Every expected problem derives from PantryError, so the menu can catch a
single type, show the message to the volunteer and keep running. Anything
that is not a PantryError is a genuine bug and is allowed to surface.
"""


class PantryError(Exception):
    """Base class for all expected PantryTrack errors."""


class ValidationError(PantryError, ValueError):
    """A value breaks a business rule, for example a negative quantity.

    It also subclasses ValueError, the type Python itself raises for bad
    values, so code that already handles ValueError handles it too.
    """


class NotFoundError(PantryError):
    """A household, donor or batch reference does not exist."""


class CollectionLimitError(PantryError):
    """A household tries to collect a second parcel within one week."""


class StockError(PantryError):
    """Stock cannot supply what was asked for, or changed after planning."""


class DataFileError(PantryError):
    """A CSV data file cannot be read or written, or holds a bad row."""
