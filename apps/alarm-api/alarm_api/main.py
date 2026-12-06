import os

from fastapi import FastAPI

from alarm_api.routes_alarms import router
from alarm_api.seed import build_seed


def create_app(alarm_api_token: str) -> FastAPI:
    if not alarm_api_token.strip():
        raise ValueError("ALARM_API_TOKEN must not be empty")

    app = FastAPI(title="Alarm Management API Simulator")

    app.state.alarm_api_token = alarm_api_token

    app.state.seed_data = build_seed()
    app.state.calculations = {}

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)

    return app


def create_app_from_env() -> FastAPI:
    return create_app(alarm_api_token=os.environ["ALARM_API_TOKEN"])
