from dataclasses import dataclass

import chromadb

from config.settings import RagSettings
from domain.models import Citation
from rag.ingestion.ingest import COLLECTION_NAME


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str]
    score: float


def build_filter(
    asset_id: str | None = None,
    asset_type: str | None = None,
    site: str | None = None,
    document_type: str | None = None,
) -> dict | None:

    conditions = []

    for key, value in {
        "asset_id": asset_id,
        "asset_type": asset_type,
        "site": site,
    }.items():
        if value:
            conditions.append({key: {"$in": list(dict.fromkeys([value, "all"]))}})

    if document_type:
        conditions.append({"document_type": document_type})

    if not conditions:
        return None

    if len(conditions) == 1:
        return conditions[0]

    return {"$and": conditions}


def retrieve(
    query: str,
    top_k: int = 5,
    asset_id: str | None = None,
    asset_type: str | None = None,
    site: str | None = None,
    document_type: str | None = None,
) -> list[RetrievedChunk]:

    if not query.strip():
        raise ValueError("Query cannot be empty")

    if top_k <= 0:
        raise ValueError("top_k must be positive")

    settings = RagSettings()

    client = chromadb.PersistentClient(path=str(settings.vector_store_url))

    collection = client.get_collection(name=COLLECTION_NAME)

    count = collection.count()

    if count == 0:
        return []

    results = collection.query(
        query_texts=[query],
        n_results=min(top_k, count),
        where=build_filter(
            asset_id=asset_id,
            asset_type=asset_type,
            site=site,
            document_type=document_type,
        ),
        include=[
            "documents",
            "metadatas",
            "distances",
        ],
    )

    retrieved = []

    for chunk_id, text, metadata, distance in zip(
        results["ids"][0],
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
        strict=True,
    ):
        score = 1.0 - distance

        if score < settings.retrieval_min_score:
            continue

        retrieved.append(
            RetrievedChunk(
                chunk_id=chunk_id,
                text=text,
                metadata=metadata,
                score=score,
            )
        )

    return retrieved


def build_citations(
    chunks: list[RetrievedChunk],
) -> list[Citation]:

    return [
        Citation(
            n=index,
            kind="document",
            source=chunk.metadata["source"],
            section=chunk.metadata["section"],
            score=round(chunk.score, 4),
            passage=chunk.text,
        )
        for index, chunk in enumerate(chunks, start=1)
    ]
