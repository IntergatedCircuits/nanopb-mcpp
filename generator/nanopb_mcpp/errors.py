# SPDX-License-Identifier: Zlib
"""Report errors in the user's input separately from internal errors."""

from __future__ import annotations

from collections.abc import Iterable

from .model import Location


class UserError(Exception):
    """Report a problem with the input: a schema, an option or a parameter.

    The plugin prints these as `file:line: message`, without a traceback.
    """

    def __init__(self, message: str, location: Location | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.location = location

    def __str__(self) -> str:
        if self.location is not None:
            return f"{self.location}: {self.message}"
        return self.message


class UserErrors(Exception):
    """Collect several `UserError`s, so that one run reports all of them."""

    def __init__(self, errors: Iterable[UserError]) -> None:
        self.errors = list(errors)
        super().__init__("\n".join(str(e) for e in self.errors))
