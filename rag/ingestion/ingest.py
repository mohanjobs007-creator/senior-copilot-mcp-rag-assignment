from pathlib import Path

import chromadb

from config.settings import RagSettings
from rag.ingestion.document_loader import load_documents

COLLECTION_NAME = "incident_knowledge"


def ingest_documents() -> int:
    settings = RagSettings()

    chunks = load_documents(Path(settings.document_path))

    client = chromadb.PersistentClient(path=str(settings.vector_store_url))

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}},
    )

    ids = [chunk.chunk_id for chunk in chunks]

    documents = [chunk.text for chunk in chunks]

    metadatas = [chunk.metadata for chunk in chunks]

    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas,
    )

    existing_ids = collection.get(include=[])["ids"]
    stale_ids = sorted(set(existing_ids) - set(ids))

    if stale_ids:
        collection.delete(ids=stale_ids)

    return collection.count()


if __name__ == "__main__":
    count = ingest_documents()
    print(f"Successfully indexed {count} chunks")
