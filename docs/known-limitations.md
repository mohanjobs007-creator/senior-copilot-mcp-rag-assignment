# Known Limitations and Future Improvements

## Scope

This is a local evaluation implementation using synthetic alarm, ticket and document records. It is not intended for production operation or public access.

| Limitation | Future improvement |
|---|---|
| No GUI authentication, independent MCP caller authentication or role-based permissions | Add identity, authorization, network controls and security testing before multi-user deployment |
| Human approval is enforced in the trusted application path; it is not an authenticated authorization token | Enforce server-side identity and approval policies for production writes |
| Duplicate checks and same-key idempotency do not guarantee uniqueness across concurrent distinct submissions | Introduce transactional uniqueness/business rules appropriate to the real ticket system |
| Gemini may produce invalid structured output, hit rate limits or become unavailable | Add bounded provider retries, targeted output repair, explicit latency budgets and resilient provider handling |
| LLM chooses operations and filters within a finite iteration budget | Add completeness checks for paginated rankings, explicit evidence coverage checks and stronger scenario tests |
| Citation references and core draft IDs are validated, not all claim-level factual entailment or every linked identifier | Add stronger claim/source checks, conflicting evidence tests and reviewer feedback |
| Prompt-injection mitigation uses untrusted evidence framing, limited tools and write separation | Add adversarial real-model evaluations; do not claim complete prompt-injection immunity |
| Small synthetic Markdown corpus and semantic search only | Evaluate on representative real documents with authorization-aware retrieval, ingestion formats and measured relevance |
| ChromaDB dependency audit reported advisories without verified fixes | Track patched releases or migrate to a verified alternative; see security.md. Embedded/local use reduces exposure but does not fix vulnerabilities |
| Conversation history and approval audit are session-local | Add durable, access-controlled state and audit retention if required |
| Lightweight tracing and readiness checks; no full distributed telemetry | Add end-to-end correlation, structured centralized logs and metrics, protocol-level readiness checks |
| Shared Docker image and local SQLite/ChromaDB volumes | Optimize images, persistence and operational controls for production workloads |
| Automated E2E uses a scripted LLM; ordinary CI does not run the live scenario | Add service-backed CI integration and separate real-model evaluation; keep test evidence explicit |
| Static analysis currently targets configuration | Extend type checking to additional modules as appropriate |

## Verification status

Use the actual pytest output, coverage report, CI results, GUI screenshots and video to establish what was exercised. A committed test file is not evidence that it passed. The live ticket-write path, follow-up context, full ranking coverage, degraded scenario and clean-environment setup should be demonstrated or reported accurately if not verified. Do not claim production readiness or successful security remediation.


## Manual Acceptance Testing Results

| Scenario | Result |
|---|---|
| Combined MCP and RAG investigation | Partial pass |
| Highest-priority active alarm | Partial pass |
| Historical ticket enrichment | Partial pass |
| Conversation context retention | Pass |
| Incident drafting | Pass after planner improvements |
| Correlated assets and open tickets | Pass |
| Failure handling | Partial pass |
| Human-approved ticket creation | Pass |
| Existing ticket detection | Pass |

### Remaining limitations

- LLM-driven tool selection may occasionally terminate before collecting sufficient evidence.
- Complete alarm priority ranking is not consistently verified.
- Intermittent LLM HTTP 503 errors are handled using bounded exponential retries.
- Incident drafts with unverifiable identifiers are rejected.
- Generated approval messages may occasionally be inconsistent with draft validation results.
- ChromaDB dependency vulnerabilities remain documented in the security assessment.
- The application is intended for controlled local evaluation, not production deployment.