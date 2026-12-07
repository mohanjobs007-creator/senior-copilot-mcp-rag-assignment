# API Integration

## Source system and contract

The candidate-built FastAPI simulator represents the Alarm Management API described in the supplied Postman collections. It uses synthetic data. The mock ticketing endpoints represent the secondary source system and share the simulator process. The copilot uses MCP for all operational reads and approved writes; only the MCP server/connector accesses these source endpoints.

## Alarm Management API surface

The following endpoint paths are taken from the supplied simulator and chaining Postman collections. The selected MCP tools expose the operations needed for the assigned use case; not every simulator endpoint needs an MCP wrapper.

| Method | Endpoint | Operation / MCP mapping |
|---|---|---|
| GET | `/health` | Source health |
| GET | `/assets/search` | `search_assets` |
| GET | `/assets/{asset_id}/metadata` | `get_asset_metadata` |
| GET | `/alarms` | `get_alarms` |
| GET | `/alarms/{alarm_id}` | `get_alarm_details` |
| POST | `/alarms/summary` | `get_alarm_summary` |
| POST | `/alarms/trends` | `get_alarm_trends` |
| POST | `/alarms/correlation` | `get_alarm_correlation` |
| POST | `/alarms/flood-analysis` | `get_alarm_flood_analysis` |
| POST | `/alarms/rationalization-candidates` | Simulator analytics capability |
| POST | `/alarms/priority-score` | `get_alarm_priority_score` |
| POST | `/recommendations/operator-actions` | `get_operator_recommendations` |
| POST | `/calculation-code/generate` | Simulator calculation generation |
| POST | `/calculation-code/execute` | Simulator calculation execution |
| GET | `/analytics/kpi-definitions` | Simulator KPI definitions |

The Postman chaining scenarios demonstrate passing returned asset IDs, alarm IDs, calculation IDs and time windows into later API calls. The production copilot's planner chooses operations dynamically rather than replaying a fixed collection sequence.

## Mock ticketing API

| Method | Endpoint | Operation |
|---|---|---|
| GET | `/tickets` | Search historical or open tickets using filters and pagination |
| GET | `/tickets/{ticket_id}` | Retrieve ticket details |
| POST | `/tickets` | Create a ticket after explicit confirmation |
| PATCH | `/tickets/{ticket_id}` | Simulator update capability; not exposed as a copilot write tool |

MCP exposes `search_historical_tickets`, `search_open_tickets`, `get_ticket_details` and `create_ticket`. Creation uses a reviewed payload, a confirmation flag and an idempotency key. The source API validates referenced assets/alarms and persists synthetic tickets in SQLite. The ticket store uses parameterized SQL and transaction-based idempotency for a repeated request key.

## Authentication, configuration and failure handling

- The connector uses `ALARM_API_BASE_URL` and `ALARM_API_TOKEN` from runtime configuration. It sends `Authorization: Bearer <token>` to the source system and does not include secrets in LLM prompts.
- Request metadata uses `trace_id`, `x-client-id`, and `x-metadata-tag` headers. The MCP client records tool status and latency, and the trace ID is propagated where a tool accepts it.
- Typed MCP contracts and client-side JSON Schema validation reject invalid arguments. Source response models provide typed contracts. Source errors and timeouts are mapped to safe application errors.
- Read-only source operations use bounded retries for selected transient failures. Ticket writes are not automatically retried by the connector. Timeouts and retries do not guarantee availability.
- Alarm and ticket list operations expose pagination. The planner can request more pages, subject to its iteration bound. Incomplete rankings must not be presented as exhaustive.

## Local validation

Use the supplied Postman collections against the source simulator at `http://localhost:8000`, with the configured demo bearer token and trace headers. Use matching seeded time windows and identifiers. For mock ticketing, use a disposable synthetic database for write tests. Do not use production credentials or data.

With the packaged services running, `docker compose ps -a` checks service state. The automated E2E test (`tests/e2e/test_copilot_e2e.py`, enabled using `RUN_E2E=1`) uses actual MCP, the API and the RAG index with a deterministic LLM substitute. It is separate from the live Gemini demonstration. See the README for startup and test instructions.
