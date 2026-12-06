import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Literal
from uuid import uuid4

import httpx

from connectors.errors import AlarmAPIError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TraceContext:
    trace_id: str = field(default_factory=lambda: uuid4().hex)
    client_id: str = "alarm-mcp"
    metadata_tag: str = "copilot"

    def headers(self) -> dict[str, str]:
        return {
            "trace_id": self.trace_id,
            "x-client-id": self.client_id,
            "x-metadata-tag": self.metadata_tag,
        }


RETRYABLE_STATUS_CODES = {
    500,
    502,
    503,
    504,
}

READ_ONLY_POST_PATHS = {
    "/alarms/summary",
    "/alarms/trends",
    "/alarms/correlation",
    "/alarms/flood-analysis",
    "/alarms/rationalization-candidates",
    "/alarms/priority-score",
    "/recommendations/operator-actions",
}


def map_http_error(status_code: int) -> AlarmAPIError:

    errors = {
        401: (
            "authentication_failed",
            "Alarm API authentication failed",
        ),
        403: (
            "authentication_failed",
            "Alarm API access denied",
        ),
        404: (
            "not_found",
            "Requested resource was not found",
        ),
        409: (
            "conflict",
            "Request conflicts with existing data",
        ),
        422: (
            "invalid_request",
            "Alarm API rejected the request",
        ),
        429: (
            "rate_limited",
            "Alarm API rate limit exceeded",
        ),
    }

    code, message = errors.get(
        status_code,
        (
            "upstream_error",
            "Alarm API request failed",
        ),
    )

    return AlarmAPIError(
        message,
        code=code,
        status_code=status_code,
    )


class AlarmAPIClient:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        retry_delay: float = 0.2,
    ) -> None:

        self._client = client
        self._retry_delay = retry_delay

    async def request(
        self,
        method: Literal["GET", "POST", "PATCH"],
        path: str,
        *,
        params: dict[str, str | int | float | bool | None] | None = None,
        payload: dict[str, object] | None = None,
        trace: TraceContext | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, object]:

        if not path.startswith("/") or path.startswith("//") or "://" in path:
            raise ValueError("Expected a relative API path")

        trace = trace or TraceContext()

        headers = trace.headers()

        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key

        retryable = method == "GET" or (method == "POST" and path in READ_ONLY_POST_PATHS)

        max_attempts = 3 if retryable else 1

        for attempt in range(1, max_attempts + 1):
            try:
                response = await self._client.request(
                    method=method,
                    url=path,
                    params=params,
                    json=payload,
                    headers=headers,
                )

            except httpx.TimeoutException:
                error = AlarmAPIError(
                    "Alarm API request timed out",
                    code="timeout",
                )

            except httpx.NetworkError:
                error = AlarmAPIError(
                    "Unable to connect to Alarm API",
                    code="connection_failed",
                )

            except httpx.RequestError:
                raise AlarmAPIError(
                    "Alarm API communication failed",
                    code="connection_failed",
                ) from None

            else:
                if response.is_success:
                    try:
                        data = response.json()
                    except ValueError:
                        raise AlarmAPIError(
                            "Alarm API returned invalid JSON",
                            code="invalid_response",
                        ) from None

                    if not isinstance(data, dict):
                        raise AlarmAPIError(
                            "Unexpected API response structure",
                            code="invalid_response",
                        )

                    return data

                error = map_http_error(response.status_code)

                if response.status_code not in RETRYABLE_STATUS_CODES:
                    raise error

            if attempt == max_attempts:
                raise error from None

            logger.warning(
                "Alarm API retry trace_id=%s attempt=%s code=%s",
                trace.trace_id,
                attempt,
                error.code,
            )

            delay = self._retry_delay * 2 ** (attempt - 1)

            await asyncio.sleep(delay)

        raise RuntimeError("Unexpected retry state")


@asynccontextmanager
async def open_alarm_client(
    *,
    base_url: str | None = None,
    token: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    retry_delay: float = 0.2,
) -> AsyncIterator[AlarmAPIClient]:

    if base_url is None:
        base_url = os.environ["ALARM_API_BASE_URL"]

    if token is None:
        token = os.environ["ALARM_API_TOKEN"]

    if not token.strip():
        raise ValueError("Alarm API token is required")

    async with httpx.AsyncClient(
        base_url=base_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        timeout=httpx.Timeout(
            10.0,
            connect=3.0,
        ),
        transport=transport,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        yield AlarmAPIClient(
            client,
            retry_delay=retry_delay,
        )
