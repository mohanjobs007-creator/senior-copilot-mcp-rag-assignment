import os
from pathlib import Path

from fastapi import FastAPI

from alarm_api.routes_alarms import router
from alarm_api.routes_tickets import router as ticket_router
from alarm_api.seed import build_seed
from alarm_api.ticket_seed import build_ticket_seed
from alarm_api.ticket_store import TicketStore
from alarm_api.middleware import register_trace_middleware


def create_app(
    alarm_api_token: str,
    ticket_db_path: Path | None = None,
) -> FastAPI:

    if not alarm_api_token.strip():
        raise ValueError("ALARM_API_TOKEN must not be empty")

    app = FastAPI(title="Alarm Management API Simulator")

    register_trace_middleware(app)

    app.state.alarm_api_token = alarm_api_token
    app.state.seed_data = build_seed()
    app.state.calculations = {}

    if ticket_db_path is not None:
        store = TicketStore(ticket_db_path)

        store.initialize(build_ticket_seed(app.state.seed_data))

        app.state.ticket_store = store
        app.include_router(ticket_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)

    return app


def create_app_from_env() -> FastAPI:
    return create_app(
        alarm_api_token=os.environ["ALARM_API_TOKEN"],
        ticket_db_path=Path(os.getenv("TICKET_DB_PATH", "data/tickets.db")),
    )
