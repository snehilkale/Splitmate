class SplitMateError(Exception):
    """Base class for expected, user-facing errors."""


class ValidationError(SplitMateError):
    """Invalid user input."""


class NotFoundError(SplitMateError):
    """Referenced entity does not exist."""


class DuplicateError(SplitMateError):
    """Entity already exists."""


class InvariantError(SplitMateError):
    """An internal accounting invariant was violated."""
