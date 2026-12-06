from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str]


METADATA_FIELDS = {
    "Document type": "document_type",
    "Asset type": "asset_type",
    "Asset ID": "asset_id",
    "Site": "site",
}


def split_text(
    text: str,
    chunk_size: int = 120,
    overlap: int = 20,
) -> list[str]:

    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Invalid chunk size or overlap")

    words = text.split()

    if not words:
        return []

    if len(words) <= chunk_size:
        return [text.strip()]

    chunks = []
    step = chunk_size - overlap

    for start in range(0, len(words), step):
        end = start + chunk_size
        chunks.append(" ".join(words[start:end]))

        if end >= len(words):
            break

    return chunks


def load_document(path: Path) -> list[DocumentChunk]:
    content = path.read_text(encoding="utf-8")

    title = path.stem
    metadata: dict[str, str] = {}
    sections: list[tuple[str, str]] = []

    current_section = "Introduction"
    current_lines: list[str] = []

    for line in content.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            continue

        if line.startswith("## "):
            if current_lines:
                sections.append((current_section, "\n".join(current_lines)))

            current_section = line[3:].strip()
            current_lines = []
            continue

        key, separator, value = line.partition(":")

        if current_section == "Introduction" and separator and key in METADATA_FIELDS:
            metadata[METADATA_FIELDS[key]] = value.strip()
            continue

        current_lines.append(line)

    if current_lines:
        sections.append((current_section, "\n".join(current_lines)))

    missing = set(METADATA_FIELDS.values()) - metadata.keys()

    if missing:
        raise ValueError(f"Missing metadata in {path.name}: {sorted(missing)}")

    chunks = []

    for section, text in sections:
        for chunk_text in split_text(text):
            chunk_id = f"{path.stem}-{len(chunks) + 1:03d}"

            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    text=chunk_text,
                    metadata={
                        **metadata,
                        "source": path.name,
                        "title": title,
                        "section": section,
                    },
                )
            )

    return chunks


def load_documents(
    directory: Path,
) -> list[DocumentChunk]:

    chunks = []

    for path in sorted(directory.glob("*.md")):
        chunks.extend(load_document(path))

    if not chunks:
        raise ValueError("No document chunks found")

    return chunks
