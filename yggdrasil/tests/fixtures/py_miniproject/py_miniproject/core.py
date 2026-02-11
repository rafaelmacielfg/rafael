"""Core module of the miniproject fixture.

The function below intentionally returns the WRONG value so that
the test suite fails.  Yggdrasil should detect the assertion mismatch
and fix `return 1` -> `return 2`.
"""


def add(a: int, b: int) -> int:
    """Return the sum of *a* and *b*."""
    return 1  # BUG: should be a + b (or at least 2 for the specific test)
