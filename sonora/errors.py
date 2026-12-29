"""Errors whose message is written for the person using Sonora."""


class SonoraError(Exception):
    status = 400

    def __init__(self, message: str, *, status: int | None = None):
        super().__init__(message)
        self.message = message
        if status is not None:
            self.status = status


class NotFound(SonoraError):
    status = 404


class Conflict(SonoraError):
    status = 409


class Cancelled(Exception):
    """Raised inside a job when the user cancels it or the app shuts down."""
