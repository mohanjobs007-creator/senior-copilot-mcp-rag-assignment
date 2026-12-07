# Incident and Ticket Enrichment Copilot

A local, production-oriented reference implementation of the assigned **Incident and Ticket Enrichment Copilot** use case. It combines structured alarm and ticket data accessed through a candidate-developed MCP server with document retrieval (RAG) in a single conversational workflow. All operational data and support documents are synthetic.

## Capabilities

- Natural-language investigation with recent conversation context, dynamic MCP tool discovery, schema-aware invocation and multi-step planning.
- Alarm prioritization, asset context, correlation, historical and open ticket searches, and operator recommendations.
- Retrieval of relevant troubleshooting and escalation guidance with metadata filtering, source citations and low-confidence handling.
- Structured incident drafts with editable fields, similar tickets, evidence and execution traces in a Streamlit GUI.
- Explicit user confirmation before ticket creation, duplicate checks, idempotency keys and a session-level approval audit trail.
- Graceful reporting of missing evidence, invalid tool calls and partial source failures.

## Architecture

![Architecture: MCP and RAG paths](docs/architecture-diagram.png)

Streamlit hosts the copilot backend. A Gemini-based planner selects read-only MCP tools or document retrieval actions in a bounded Python loop (default 12 steps). Observations from earlier calls supply identifiers and evidence for subsequent actions. The MCP server connects to the FastAPI Alarm Management and mock ticketing simulator using authenticated HTTP requests. The copilot does not bypass MCP to access alarm or ticket APIs. The embedded ChromaDB retriever provides document passages. A structured response generator combines evidence, validates citation references and draft identities, and reports uncertainty. Ticket writes use a separate, explicitly confirmed application path rather than the LLM planner.

## Technology stack

| Layer | Technology |
|---|---|
| Runtime and contracts | Python 3.12, Pydantic, pydantic-settings |
| GUI | Streamlit |
| Orchestration and LLM | Bounded Python async loop, Gemini REST API, HTTPX |
| MCP | Python MCP SDK / FastMCP, Streamable HTTP |
| Source systems | FastAPI, Uvicorn, synthetic seed data, SQLite ticket persistence |
| Document RAG | Markdown loader, all-MiniLM-L6-v2 embeddings, embedded ChromaDB cosine index |
| Engineering | Pytest, pytest-cov, Ruff, Mypy, pip-audit, GitHub Actions, Docker Compose |

## Quick start (recommended: Docker Compose)

Prerequisites: Git, a running Docker Desktop or Docker Engine with Compose v2, internet access for dependency/model downloads and Gemini requests, and a valid Gemini API key and accessible model. Run the commands from the repository root. On Windows, Git Bash is suitable for the shell examples.

```bash
cp .env.example .env
```

Edit `.env` locally. At minimum configure `ALARM_API_TOKEN`, `LLM_PROVIDER=gemini`, `LLM_MODEL` and `LLM_API_KEY`. Use a Gemini model available to your account. Do not commit `.env` or put credentials in screenshots.

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps -a
```

Open [the copilot GUI](http://localhost:8501). Discover MCP tools from the sidebar, then enter one of the sample questions below.

| Compose service | Expected state | Host access |
|---|---|---|
| `alarm-api` | Healthy | `http://localhost:8000/docs` |
| `alarm-mcp` | Healthy | `http://localhost:9000/mcp` (MCP protocol endpoint) |
| `rag-ingest` | Exited (0) | One-time index creation job |
| `frontend` | Healthy | `http://localhost:8501` |

The first ingestion may take longer while the embedding model is downloaded. Named volumes preserve the vector index, model cache and ticket data. The frontend starts after its dependencies are ready. Stop manually running Python services on ports 8000, 9000 and 8501 before starting Compose.

```bash
docker compose logs --tail=100
docker compose down
```

Do not use `docker compose down -v` unless you intentionally want to delete the persisted synthetic database, index and cache.

## Configuration

See [`.env.example`](.env.example) for the full configuration template. The following settings describe the main runtime paths; Compose supplies internal service URLs and container paths automatically.

| Variable | Purpose | Example for host development |
|---|---|---|
| `ALARM_API_BASE_URL` | Source API URL used by MCP connector | `http://localhost:8000` |
| `ALARM_API_TOKEN` | Source API bearer credential | `demo-token` (local demo only) |
| `MCP_SERVER_URL` | Copilot MCP endpoint | `http://localhost:9000/mcp` |
| `LLM_PROVIDER` | Implemented LLM provider | `gemini` |
| `LLM_MODEL` | Model available to your Gemini account | `gemini-3.5-flash-lite` (verify availability) |
| `LLM_API_KEY` | Gemini credential | Set privately |
| `DOCUMENT_PATH` | Corpus directory | `./rag/documents` |
| `VECTOR_STORE_URL` | Local persistent vector index directory | `./.chroma` |
| `EMBEDDING_MODEL` | Embedding configuration | `all-MiniLM-L6-v2` (current default embedding implementation) |
| `RETRIEVAL_MIN_SCORE` | Minimum similarity score | `0.35` |

The source connector uses the configured bearer token. Docker injects credentials at runtime; the environment file is excluded from image build context. The GUI and MCP service are intended for trusted local use, not public access.

## MCP server

The candidate-developed FastMCP server lives in `mcp-servers/alarm-management/alarm_mcp/`. It exposes typed operations backed by the Alarm Management simulator and mock ticketing endpoints, with discovery, validated contracts, trace propagation and safe error mapping. Read operations use bounded retries for selected transient failures; writes are not automatically retried by the source connector.

### Start MCP independently of the GUI and RAG

With `.env` configured, run:

```bash
docker compose up --build -d alarm-api alarm-mcp
docker compose ps alarm-api alarm-mcp
```

MCP endpoint: `http://localhost:9000/mcp`. This starts only the source and MCP services (not the GUI or ingestion job). A host Python client can discover the tools using the script below after installing dependencies.

### Tool list

| Tool | Purpose |
|---|---|
| `server_status` | Check MCP status using a required `client_name` argument |
| `search_assets` | Resolve asset names/tags into identifiers |
| `get_asset_metadata` | Get asset details and site context |
| `get_alarms` | Retrieve filtered, paginated alarms |
| `get_alarm_details` | Retrieve an individual alarm |
| `get_alarm_summary` | Group alarm counts and selected KPIs |
| `get_alarm_trends` | Retrieve alarm trends |
| `get_alarm_correlation` | Find correlated assets/alarms |
| `get_alarm_flood_analysis` | Investigate alarm floods |
| `get_alarm_priority_score` | Retrieve alarm priority score and factors |
| `get_operator_recommendations` | Retrieve operator action guidance |
| `search_historical_tickets` | Search prior incident records |
| `search_open_tickets` | Find open tickets, including alarm-linked records |
| `get_ticket_details` | Retrieve individual ticket details |
| `create_ticket` | Create a reviewed ticket after explicit confirmation; not available to the normal planner |

See the [MCP tool catalog](docs/mcp-tool-catalog.md) for discovered schemas and example requests/responses. The catalog generation utility performs read-only calls and documents an illustrative write example without creating a ticket.

## RAG corpus and ingestion

The small synthetic Markdown corpus in `rag/documents/` includes boiler feed pump and compressor troubleshooting guides, a recurring-alarm knowledge article, historical resolution notes and escalation guidance.

The loader extracts sections, captures document/source/title/section and asset/site metadata, and splits long sections into 120-word windows with 20-word overlap. Stable chunk IDs support upsert and stale-chunk deletion. The current embedded ChromaDB implementation uses the default all-MiniLM-L6-v2 embedding function and cosine similarity. Retrieval applies metadata filters when available, selects up to five candidates per call by default, and excludes scores below 0.35. No hybrid BM25 or separate reranker is implemented. Evidence includes numbered citations to document passages and source-system observations; low-confidence or missing evidence produces warnings. Retrieved content is treated as untrusted data rather than instructions.

Compose performs ingestion automatically. To refresh the container index after corpus changes, rebuild with the updated corpus and rerun the ingestion job:

```bash
docker compose build
docker compose stop frontend
docker compose run --rm rag-ingest
docker compose up -d
```

For local Python development and tests, create a separate host index:

```bash
python -m rag.ingestion.ingest
```

See [RAG design](docs/rag-design.md) for metadata, retrieval examples, citations, protections and index refresh details.

## Local development and testing

Install Python 3.12, then create a virtual environment from the repository root.

```bash
python -m venv .venv
# Windows Git Bash:
source .venv/Scripts/activate
# Linux/macOS (instead of the Windows command):
# source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-dev.txt
```

Use the Docker startup instructions above for the services. If testing independently on the host, use the host URLs in `.env`, not the Docker service hostnames.

```bash
ruff format --check .
ruff check .
mypy config
python -m pytest -q
```

The ordinary suite covers unit, MCP, API, RAG and orchestration behaviour; opt-in tests requiring running services or real embeddings may be skipped by default. Mypy currently targets the configuration module. Generate coverage with:

```bash
python -m pytest --cov=apps --cov=connectors --cov=mcp-servers \
  --cov=rag --cov=config --cov=domain --cov-report=term-missing \
  --cov-report=html --cov-report=xml -q
```

See [coverage report](docs/coverage-report.txt) for recorded results. The CI workflow runs formatting, lint, static analysis, the default tests, coverage reporting, dependency audit and Docker build validation. The dependency audit is non-blocking; its findings must be reviewed.

### End-to-end integration test

With the Docker API and MCP server running, an active host virtual environment and the host RAG index created, execute in Git Bash or a POSIX shell:

```bash
export MCP_SERVER_URL=http://localhost:9000/mcp
python -m rag.ingestion.ingest
RUN_E2E=1 python -m pytest tests/e2e/test_copilot_e2e.py -v -s
```

This test combines the backend, live MCP server and alarm simulator, host RAG index and grounded response using a scripted LLM. It is not a live Gemini or browser automation test. Use the GUI demonstration separately to verify real-model behaviour. Do not report a test as passed without its actual output.

### Generate the MCP documentation (optional maintenance)

With the Docker MCP server running and host dependencies installed:

```bash
# Windows Git Bash
PYTHONPATH=".;apps/backend" python scripts/generate_mcp_catalog.py
# Linux/macOS
# PYTHONPATH=".:apps/backend" python scripts/generate_mcp_catalog.py
```

Review any failed examples before publishing the catalog.

## Sample interactions

The simulator uses a fixed synthetic historical dataset, with a reference date of December 5, 2026. For repeatability, specify explicit UTC dates when investigating historical alarms; do not assume the fixture continuously generates new alarms. The following prompts are intended for evaluation, not hard-coded answers:

1. **Combined acceptance scenario:** Investigate recurring high-severity alarms for Boiler Feed Pump 101 from September 6 to December 5, 2026. Identify likely contributing factors, retrieve the relevant operating procedure and provide recommended actions with source evidence.
2. Prepare an incident for the highest-priority active alarm in EastRefinery. Compare available priority scores and flag any incomplete ranking.
3. Prepare an incident draft for the active Compressor 301 alarm. Include similar historical tickets, recommended actions and troubleshooting procedures.
4. Summarize the issue, likely cause, affected asset and recommended action. (Follow-up to a previous investigation.)
5. Add the applicable troubleshooting procedure to the ticket draft.
6. Show open tickets linked to correlated assets for Boiler Feed Pump 101. Use the synthetic historical window when appropriate.
7. **Degraded scenario:** Investigate an asset that does not exist, such as Nonexistent Asset XYZ. Check for clarification or missing-evidence warnings rather than invented alarm data.

For a ticket write, review the generated draft, edit the available fields, prepare the preview, inspect duplicate checks, confirm explicitly and submit. If an existing linked open ticket is found, creation is blocked. A successful creation returns a ticket identifier; a draft by itself is not a created ticket. Use disposable synthetic data for demonstrations.

## Repository structure

| Directory or file | Responsibility |
|---|---|
| `apps/backend/copilot/` | Planner, orchestration, MCP client, generation, approval |
| `apps/frontend/` | Streamlit GUI |
| `apps/alarm-api/` | Alarm API simulator and mock ticketing source |
| `mcp-servers/alarm-management/` | Candidate-developed MCP server |
| `rag/` | Corpus, ingestion, retrieval and RAG tests |
| `connectors/` | Source API connector |
| `domain/`, `config/` | Typed models and environment settings |
| `tests/`, `test-data/` | Automated tests and synthetic fixtures |
| `scripts/` | Development and documentation utilities |
| `docs/` | Design, contracts, security and test evidence |
| `.github/workflows/ci.yml` | CI pipeline |
| `Dockerfile`, `docker-compose.yml`, `Makefile` | Packaging and developer commands |

The alarm and mock ticketing APIs share one simulator service. The backend is embedded in the GUI process, while the MCP server is separately runnable. The retrieval index is embedded rather than an externally hosted vector database.

## Assumptions and known limitations

- Local single-user evaluation with synthetic records; no real ServiceNow or production system integration.
- Gemini requires network access and a valid key. The provider abstraction permits future replacement, but only Gemini is implemented.
- No GUI authentication or independent MCP caller authentication. Source API bearer authentication and application-level read/write separation are not substitutes for production identity and authorization.
- Session-local conversation/audit state, lightweight tracing, limited corpus and bounded LLM planning; exhaustive ranking and claim-level factual validation are not guaranteed.
- Creation supports explicit confirmation, duplicate checks and same-key idempotency; concurrent submissions with different keys may still race. Ticket update exists in the simulator but is not a copilot write tool.
- Known ChromaDB dependency advisories remain a residual risk. Local embedded use reduces exposure but is not a verified patch. See [security](docs/security.md) and do not expose the demonstration publicly.
- Automated E2E is opt-in and scripted; static analysis currently covers configuration. Review actual test and CI evidence before making readiness claims.

Further improvements are described in [known limitations](docs/known-limitations.md) and [design decisions](docs/design-decisions.md).

## Documentation

- [Architecture](docs/architecture.md) and [architecture diagram](docs/architecture-diagram.png)
- [MCP tool catalog](docs/mcp-tool-catalog.md)
- [API integration](docs/api-integration.md)
- [RAG design](docs/rag-design.md)
- [Design decisions](docs/design-decisions.md)
- [Known limitations and future improvements](docs/known-limitations.md)
- [Security](docs/security.md)
- [Coverage report](docs/coverage-report.txt)

## Demo and evaluation evidence

**Pending Module I:** Add the uploaded, evaluator-accessible demo video link (maximum 10 minutes) and links to actual screenshots or recordings of discovery, MCP execution trace, RAG citations, successful incident enrichment/approval and a degraded scenario. Replace this note before submitting. Verify repository permissions and actual CI/test results.

## License

See [LICENSE](LICENSE) for license terms.


## Demo Video

[Watch the Incident and Ticket Enrichment Copilot Demo](YOUR_GOOGLE_DRIVE_LINK)

The demonstration covers MCP tool discovery, combined MCP and RAG
investigation, human-approved ticket creation, failure handling,
Docker deployment and automated testing.