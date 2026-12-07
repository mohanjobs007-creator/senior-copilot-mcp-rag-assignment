# Design Decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| FastAPI source simulator and SQLite ticket store | Follow the supplied API contract; provide local persistent synthetic ticketing without an external enterprise account | Not a production ServiceNow/Jira integration |
| FastMCP server and Streamable HTTP | Discoverable typed tool contracts and an independently runnable server | An additional network boundary; MCP caller authentication is not implemented |
| Gemini provider with JSON response validation | Dynamic intent and next-action planning; existing API access | Nondeterminism, network latency, provider quotas and possible invalid outputs |
| Bounded Python plan-act-observe loop | Satisfy dynamic orchestration without introducing an additional agent framework | Planner-driven coverage and ordering are not guaranteed; bound may truncate a large investigation |
| Read-only planner and separate write handler | Reduce tool misuse; require review of the actual ticket payload | Local trusted application boundary rather than multi-user authorization |
| Existing-ticket prechecks and idempotency | Reduce duplicate tickets and safely identify retries of the same submission | Different keys in concurrent requests may still produce duplicates |
| Markdown corpus and section-aware overlapping chunks | Small representative, reproducible support knowledge base with meaningful metadata | No general PDF/OCR pipeline or large-corpus optimization |
| Embedded ChromaDB, cosine similarity and metadata filters | Simple local persistence and relevant asset/site retrieval | Dependency risk; no standalone vector service or high-availability deployment |
| Programmatic citations and identifier validation | Trace actual evidence and reject fabricated citation numbers/core draft IDs | Does not establish semantic entailment or verify every generated assertion |
| Streamlit with session-local state | Python-native GUI with chat, evidence and review controls | No durable conversation history or user authentication; local evaluation only |
| One Docker image and Compose services | Reproducible local deployment and dependency ordering | Shared dependency footprint and slower initial embedding model download |
| Mocked LLM for automated integration tests | Deterministic tests without API credentials or quota | Real LLM behavior must also be demonstrated separately |

No LangGraph, Kubernetes, Redis, OAuth or separate backend HTTP service is needed for the selected local demonstration. The alarm priority score is shown for human review; the proposed ticket priority is constrained to P1–P4, not derived from an invented severity-to-priority mapping.
