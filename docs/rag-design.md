# RAG Design

## 1. Purpose

The RAG component retrieves relevant industrial knowledge
to support alarm investigation and incident ticket enrichment.

## 2. Document Corpus

The corpus contains six synthetic Markdown documents across
four categories:

- Troubleshooting guides
- Support knowledge articles
- Historical resolution notes
- Escalation procedures

The documents contain simulated industrial information,
not confidential or official ABB operating procedures.

## 3. Ingestion Flow

Markdown documents
-> Text extraction
-> Section-based chunking
-> Metadata capture
-> Embedding generation
-> Persistent ChromaDB index

Implementation:
- rag/ingestion/document_loader.py
- rag/ingestion/ingest.py

## 4. Text Extraction and Chunking

Documents are read using Python UTF-8 text extraction.

Markdown headings define document sections.

Long sections are split using:

- Maximum chunk size: 120 words
- Overlap: 20 words

Short sections are preserved without unnecessary splitting.

The current sample corpus produces 23 chunks.

## 5. Metadata

Each chunk contains:

- Chunk ID
- Document type
- Asset type
- Asset ID
- Site
- Source filename
- Document title
- Section

General-purpose documents use "all" for applicable asset
and site metadata.

## 6. Embedding Model and Vector Index

Model: all-MiniLM-L6-v2

Embedding dimensions: 384

Execution: Local CPU using ChromaDB's default embedding function.

Vector database: ChromaDB

Collection: incident_knowledge

Storage: .chroma/

Similarity metric: Cosine

No external embedding API key is required.

## 7. Retrieval and Ranking

Queries are converted into embeddings and matched against
the indexed document vectors.

Results are ranked using cosine similarity.

Similarity score = 1 - cosine distance.

The default top-k value is 5.

The initial minimum similarity threshold is 0.35.

This implementation uses semantic vector search.
Hybrid search and reranking are not currently implemented.

## 8. Metadata Filtering

Retrieval supports filtering by:

- Asset ID
- Asset type
- Site
- Document type

Asset and site filters also include general-purpose
documents marked with "all".

## 9. Source Citations

Citations are constructed from retrieved chunks.

Each citation contains:

- Citation number
- Source filename
- Section
- Original passage
- Similarity score

Example:

Source: boiler_feed_pump_troubleshooting.md

Section: Suction Pressure Low

Passage: Potential causes include low upstream deaerator
level, feedwater valve deviation and pressure sensor faults.

Observed similarity score: 0.4513

Query: What causes low suction pressure?

Asset: AST-BFP-101

The score is a measure of semantic similarity,
not a probability of factual correctness.

## 10. Low-Relevance and No-Result Handling

Chunks below the configured similarity threshold are rejected.

When no usable chunks remain, the context layer returns:

"Insufficient relevant document evidence."

An unrelated chocolate cake query returned zero chunks
during local smoke testing.

The threshold requires broader evaluation before
production deployment.

## 11. Prompt-Injection Protection

Retrieved documents are treated as untrusted reference data.

The context layer separates system instructions from
serialized document evidence.

Document instructions must not authorize tool execution,
credential disclosure or ticket creation.

During orchestration integration, grounded generation
will be separated from write-capable tool execution.

Ticket creation requires explicit user confirmation.

Evidence packaging tests are implemented.
End-to-end LLM prompt-injection tests remain pending.

## 12. Index Refresh

Run:

    python -m rag.ingestion.ingest

Stable chunk IDs and upsert operations prevent duplicate
records during repeated ingestion.

Stale chunk IDs are removed when the corpus is refreshed.

Changing the embedding model requires rebuilding
the index with the new embedding configuration.

The generated vector database is excluded from Git.

## 13. Automated Testing

Run:

    python -m pytest rag/tests/ -v

Run with real embeddings:

    RAG_RUN_REAL_EMBEDDINGS=1 python -m pytest rag/tests/ -v

Tests cover ingestion, chunking, metadata, unique IDs,
filtering, similarity thresholds, citation correctness,
no-result handling and untrusted evidence packaging.

The real embedding integration test uses a temporary
vector database.

## 14. Current Limitations

- Markdown document extraction only.
- Small synthetic document corpus.
- Initial similarity threshold based on limited examples.
- No hybrid search or reranking.
- Grounded LLM generation and GUI integration are
  implemented in subsequent modules.