import json
import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response


logger = logging.getLogger("uvicorn.error")


def register_trace_middleware(app: FastAPI) -> None:

    @app.middleware("http")
    async def trace_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:

        trace_id = request.headers.get("trace_id") or uuid4().hex

        client_id = request.headers.get("x-client-id", "")

        metadata_tag = request.headers.get("x-metadata-tag", "")

        request.state.trace_id = trace_id
        request.state.client_id = client_id
        request.state.metadata_tag = metadata_tag

        start = perf_counter()

        response = await call_next(request)

        duration_ms = round((perf_counter() - start) * 1000, 2)

        response.headers["trace_id"] = trace_id

        if client_id:
            response.headers["x-client-id"] = client_id

        if metadata_tag:
            response.headers["x-metadata-tag"] = metadata_tag

        logger.info(
            json.dumps(
                {
                    "event": "api_request",
                    "trace_id": trace_id,
                    "client_id": client_id,
                    "metadata_tag": metadata_tag,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )

        return response
