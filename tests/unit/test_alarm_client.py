import httpx
import pytest

from connectors.alarm_client import (
    TraceContext,
    open_alarm_client,
)
from connectors.errors import AlarmAPIError

TEST_TOKEN = "demo-token"  # noqa: S105


def client_for(handler):
    return open_alarm_client(
        base_url="http://alarm-api.test",
        token=TEST_TOKEN,
        transport=httpx.MockTransport(handler),
        retry_delay=0,
    )


@pytest.mark.asyncio
async def test_auth_and_trace_headers():

    def handler(request: httpx.Request):

        assert request.headers["Authorization"] == (f"Bearer {TEST_TOKEN}")

        assert request.headers["trace_id"] == "trace-001"
        assert request.headers["x-client-id"] == "alarm-mcp"
        assert request.headers["x-metadata-tag"] == "copilot"
        assert request.url.params["query"] == "pump"

        return httpx.Response(
            200,
            json={"results": []},
        )

    async with client_for(handler) as client:
        result = await client.request(
            "GET",
            "/assets/search",
            params={"query": "pump"},
            trace=TraceContext(trace_id="trace-001"),
        )

    assert result == {"results": []}


@pytest.mark.asyncio
async def test_retry_after_service_unavailable():

    attempts = 0
    trace_ids = []

    def handler(request: httpx.Request):

        nonlocal attempts

        attempts += 1
        trace_ids.append(request.headers["trace_id"])

        if attempts == 1:
            return httpx.Response(503)

        return httpx.Response(
            200,
            json={"status": "ok"},
        )

    async with client_for(handler) as client:
        result = await client.request(
            "GET",
            "/health",
        )

    assert attempts == 2
    assert result == {"status": "ok"}
    assert len(set(trace_ids)) == 1


@pytest.mark.asyncio
async def test_summary_post_can_retry():

    attempts = 0

    def handler(request: httpx.Request):

        nonlocal attempts

        attempts += 1

        if attempts == 1:
            return httpx.Response(503)

        return httpx.Response(
            200,
            json={"groups": []},
        )

    async with client_for(handler) as client:
        result = await client.request(
            "POST",
            "/alarms/summary",
            payload={"asset_ids": ["AST-BFP-101"]},
        )

    assert attempts == 2
    assert result == {"groups": []}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/tickets"),
        ("PATCH", "/tickets/INC-10001"),
    ],
)
async def test_no_automatic_write_retry(method, path):

    attempts = 0

    def handler(request: httpx.Request):

        nonlocal attempts

        attempts += 1

        assert request.headers["Idempotency-Key"] == ("write-test-001")

        raise httpx.ReadTimeout(
            "Simulated response timeout",
            request=request,
        )

    async with client_for(handler) as client:
        with pytest.raises(AlarmAPIError) as exc:
            await client.request(
                method,
                path,
                payload={"priority": "P1"},
                idempotency_key="write-test-001",
            )

    assert attempts == 1
    assert exc.value.code == "timeout"


@pytest.mark.asyncio
async def test_timeout_error():

    attempts = 0

    def handler(request: httpx.Request):

        nonlocal attempts

        attempts += 1

        raise httpx.ReadTimeout(
            "Simulated timeout",
            request=request,
        )

    async with client_for(handler) as client:
        with pytest.raises(AlarmAPIError) as exc:
            await client.request(
                "GET",
                "/alarms",
            )

    assert attempts == 3
    assert exc.value.code == "timeout"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code,error_code",
    [
        (401, "authentication_failed"),
        (404, "not_found"),
        (422, "invalid_request"),
        (429, "rate_limited"),
    ],
)
async def test_http_error_mapping(
    status_code,
    error_code,
):

    attempts = 0

    def handler(request: httpx.Request):

        nonlocal attempts

        attempts += 1

        return httpx.Response(
            status_code,
            json={"detail": "Internal upstream details"},
        )

    async with client_for(handler) as client:
        with pytest.raises(AlarmAPIError) as exc:
            await client.request(
                "GET",
                "/alarms",
            )

    assert exc.value.code == error_code
    assert exc.value.status_code == status_code
    assert attempts == 1
    assert "Internal upstream details" not in str(exc.value)


@pytest.mark.asyncio
async def test_invalid_json_response():

    def handler(request: httpx.Request):

        return httpx.Response(
            200,
            text="Invalid JSON",
        )

    async with client_for(handler) as client:
        with pytest.raises(AlarmAPIError) as exc:
            await client.request(
                "GET",
                "/alarms",
            )

    assert exc.value.code == "invalid_response"


@pytest.mark.asyncio
async def test_retry_exhausted():

    attempts = 0

    def handler(request: httpx.Request):

        nonlocal attempts

        attempts += 1

        return httpx.Response(503)

    async with client_for(handler) as client:
        with pytest.raises(AlarmAPIError) as exc:
            await client.request(
                "GET",
                "/alarms",
            )

    assert attempts == 3
    assert exc.value.code == "upstream_error"
    assert exc.value.status_code == 503
