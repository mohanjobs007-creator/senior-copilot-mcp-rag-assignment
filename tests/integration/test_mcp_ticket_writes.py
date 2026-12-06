import httpx
import pytest
from alarm_api.main import create_app
from alarm_api.ticket_write_models import TicketDraft
from alarm_mcp import tools_ticket_writes
from mcp.server.fastmcp.exceptions import ToolError

from connectors.alarm_client import open_alarm_client

TEST_TOKEN = "demo-token"  # noqa: S105


@pytest.fixture
def draft():
    return TicketDraft(
        short_description="Suction pressure investigation",
        description="Investigate low suction pressure alarm.",
        priority="P2",
        asset_id="AST-BFP-101",
        site="EastRefinery",
        alarm_ids=["AL-000958"],
    )


@pytest.fixture
def ticket_api(monkeypatch, tmp_path):
    app = create_app(
        TEST_TOKEN,
        ticket_db_path=tmp_path / "tickets.db",
    )

    def client_factory():
        return open_alarm_client(
            base_url="http://alarm-api.test",
            token=TEST_TOKEN,
            transport=httpx.ASGITransport(app=app),
            retry_delay=0,
        )

    monkeypatch.setattr(
        tools_ticket_writes,
        "open_alarm_client",
        client_factory,
    )

    return app


async def test_create_ticket_with_confirmation(
    ticket_api,
    draft,
):
    result = await tools_ticket_writes.create_ticket(
        draft=draft,
        confirmed=True,
        idempotency_key="test-create-001",
    )

    assert result.ticket_id
    assert result.status == "open"
    assert result.asset_id == draft.asset_id

    saved = ticket_api.state.ticket_store.get_ticket(result.ticket_id)

    assert saved is not None


async def test_create_ticket_without_confirmation(
    monkeypatch,
    draft,
):
    def blocked_client():
        pytest.fail("API must not be called without approval")

    monkeypatch.setattr(
        tools_ticket_writes,
        "open_alarm_client",
        blocked_client,
    )

    with pytest.raises(ToolError, match="confirmation"):
        await tools_ticket_writes.create_ticket(
            draft=draft,
            confirmed=False,
            idempotency_key="test-create-002",
        )
