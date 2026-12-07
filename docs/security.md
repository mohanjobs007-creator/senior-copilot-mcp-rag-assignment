# Dependency Security

## Known ChromaDB Vulnerabilities

Security scanning using `pip-audit` identified four unique advisories affecting ChromaDB 1.5.9:

- PYSEC-2026-311
- PYSEC-2026-3813
- PYSEC-2026-3814
- PYSEC-2026-3815

No patched release was verified during the assessment on December 7, 2026.

## Mitigating Controls

- ChromaDB is used through an embedded PersistentClient.
- No standalone ChromaDB HTTP server is exposed.
- Embedding configuration is application-controlled.
- The demonstration uses synthetic data.
- Published Docker ports are restricted to localhost.

## Residual Risk and Remediation

These controls reduce exposure but do not remediate the vulnerable dependency.

The application is intended for local evaluation only. Before production deployment, upgrade to a verified patched release or migrate to a suitable alternative vector store and execute regression and security tests.

Dependency audit findings remain visible in CI.

## Upstream References

- https://github.com/chroma-core/chroma/issues/7909
- https://pypi.org/project/chromadb/