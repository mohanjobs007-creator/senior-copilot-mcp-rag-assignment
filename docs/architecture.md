# Architecture

## Selected use case

Incident and Ticket Enrichment Copilot: investigate alarm context, find historical incidents, retrieve documented guidance, and prepare a ticket for human review. All operational records and support documents are synthetic for evaluation.

![Architecture showing MCP and RAG paths](architecture-diagram.png)

## Components

| Component | Location | Responsibility |
|---|---|---|
| GUI | `apps/frontend/app.py` | Streamlit chat, session state, discovery, evidence, ticket review and confirmation |
| Copilot | `apps/backend/copilot/` | LLM planning, bounded orchestration, grounded response generation, conversation context and approval |
| MCP client | `apps/backend/copilot/mcp_client.py` | Streamable HTTP session, discovery, JSON Schema validation, read-only tool allowlist, approved write path, execution trace |
| MCP server | `mcp-servers/alarm-management/alarm_mcp/` | Typed FastMCP tools for alarm and ticket operations |
| API connector | `connectors/` | HTTP transport, bearer authentication, trace propagation, bounded read retries and error mapping |
| Source simulator | `apps/alarm-api/alarm_api/` | FastAPI alarm endpoints and mock ticketing endpoints; synthetic alarms and SQLite ticket persistence |
| RAG ingestion | `rag/ingestion/` | Markdown extraction, section and metadata capture, chunking, embedding and index creation |
| RAG retrieval | `rag/retrieval/` | ChromaDB similarity search, metadata filtering, score threshold and citations |
| Domain and configuration | `domain/`, `config/` | Pydantic contracts and environment-based settings |
| LLM provider | `apps/backend/copilot/llm.py` | Gemini JSON generation over HTTPS |

## Request flow

1. A user submits a question in Streamlit. A per-session `CopilotService` retains recent conversation context.
2. The backend initializes an MCP session, discovers tools and exposes only its read-only allowlist to the planner.
3. Gemini proposes a typed planning decision. The orchestration loop validates the decision and tool arguments, invokes the selected MCP tool, and appends the returned observation. Later decisions can use actual asset/alarm identifiers from earlier observations.
4. The MCP server calls the source API using a configured bearer token and trace metadata. The copilot does not directly access the alarm API.
5. The planner can request relevant support documents. The retriever queries the embedded ChromaDB index using semantic similarity and applicable asset/site filters. Low-score results are excluded. Retrieved passages remain separate from planner instructions.
6. The loop stops on completion, clarification, repeated action, planning failure, or the configured iteration bound (default 12). Available evidence and warnings are retained.
7. The generator constructs numbered citations from actual MCP and RAG evidence and asks Gemini for a structured response. Pydantic validates the response, citation numbers are checked, and draft asset/alarm identities must match observed records. Historical causes remain hypotheses, not verified current causes.
8. The GUI displays the response, document citations, historical/open tickets when retrieved, retrieval scores and the MCP execution trace.

## Human approval and ticket persistence

An incident draft is not a write. The application prepares a ticket payload, checks existing alarm-linked tickets through MCP and obtains alarm priority scores. The user can edit the title, description and proposed priority, then review the exact updated preview. Explicit confirmation is required before the separate approved-write client method invokes `create_ticket`. The submission checks existing tickets again and passes an idempotency key to the mock ticketing API. The returned ticket identifier or error is shown in the GUI. The LLM cannot access the write tool through its normal invocation path.

## Ingestion and retrieval

The representative corpus contains troubleshooting guides, support knowledge articles, historical resolution notes and escalation procedures. The Markdown loader creates section-based chunks with metadata and stable chunk IDs. Long sections use overlapping word windows (120 words, 20-word overlap). The embedded ChromaDB collection uses cosine similarity and its default all-MiniLM-L6-v2 embedding function. Retrieval defaults to five candidates per call and a 0.35 minimum similarity score. See [RAG design](rag-design.md) for details.

## Deployment and trust boundaries

Docker Compose builds one shared Python image and runs `alarm-api`, `alarm-mcp`, `rag-ingest` and `frontend`. The frontend contains the copilot backend and embedded retrieval client; no separate backend HTTP service is required. Ingestion is a one-time job that must complete before the frontend starts. The API and MCP services have readiness checks and the frontend has a health check. Named volumes store tickets, vectors and the embedding cache. Published ports are bound to localhost for this local demonstration.

The source API uses bearer authentication; Gemini uses a runtime API key over HTTPS. Credentials are environment variables excluded from the image and repository. The application has no GUI identity management or independent MCP caller authentication and must not be exposed as a public service. User confirmation is a local application control, not a substitute for authentication. Retrieved content and model output are untrusted data; tool authorization is enforced in application code. See [security](security.md) and [known limitations](known-limitations.md).

## Observability

MCP invocations record a trace ID, tool name, duration, status and safe error message. The connector propagates trace metadata to source requests. RAG observations contain retrieval queries, source/chunk identifiers and similarity scores. The GUI displays investigation traces and a session-level ticket approval audit trail. This is lightweight application tracing rather than a full distributed telemetry deployment; approval preparation and submission use separate MCP sessions.
