"""Cross-cutting request handling: correlation, timing, and error shape.

One middleware rather than three because they share the same span of the request and
splitting them would mean three passes over every call for no benefit.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.observability.logging import correlation_id, get_logger, principal_oid

logger = get_logger(__name__)

CORRELATION_HEADER = "x-correlation-id"


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # An id supplied by the caller is honoured so a trace can be followed from the
        # browser through the API into Azure Monitor.
        incoming = request.headers.get(CORRELATION_HEADER) or f"req-{uuid.uuid4().hex[:16]}"
        correlation_token = correlation_id.set(incoming)
        oid_token = principal_oid.set("-")
        started = time.monotonic()

        try:
            response = await call_next(request)
        except Exception:
            duration = int((time.monotonic() - started) * 1000)
            logger.exception(
                "request.failed",
                method=request.method,
                path=request.url.path,
                duration_ms=duration,
            )
            # Nothing internal reaches the client: no stack, no exception type, no
            # query. The correlation id is what connects their report to the trace.
            response = JSONResponse(
                status_code=500,
                content={
                    "detail": "the request could not be completed",
                    "correlation_id": incoming,
                },
            )
        else:
            duration = int((time.monotonic() - started) * 1000)
            logger.info(
                "request.completed",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=duration,
            )
        finally:
            correlation_id.reset(correlation_token)
            principal_oid.reset(oid_token)

        response.headers[CORRELATION_HEADER] = incoming
        return response
