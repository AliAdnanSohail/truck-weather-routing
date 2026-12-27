"""Turn domain errors into consistent ``{"detail": "..."}`` JSON responses."""

from __future__ import annotations

import logging

from rest_framework.response import Response
from rest_framework.views import exception_handler

from ..exceptions import PlannerError

logger = logging.getLogger(__name__)


def api_exception_handler(exc: Exception, context: dict) -> Response | None:
    if isinstance(exc, PlannerError):
        return Response({"detail": exc.message}, status=exc.status_code)
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled error in %s", context.get("view"))
        return Response({"detail": "Something went wrong on the server."}, status=500)
    return response
