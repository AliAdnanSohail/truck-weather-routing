"""Domain errors. The API layer maps each one to an HTTP status."""

from __future__ import annotations


class PlannerError(Exception):
    """Base class for errors the client should see as a readable message."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NoRouteFoundError(PlannerError):
    """The routing provider could not connect the two places by road."""

    status_code = 422


class ForecastUnavailableError(PlannerError):
    """The trip falls outside the window the weather provider can forecast."""

    status_code = 422


class UpstreamError(PlannerError):
    """A third-party provider failed, timed out or rate-limited us."""

    status_code = 502
