MAX_EMBEDDING_INPUT_CHARS = 6000
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_DOCUMENT_CHUNKS = (
    MAX_UPLOAD_BYTES + MAX_EMBEDDING_INPUT_CHARS - 1
) // MAX_EMBEDDING_INPUT_CHARS


def normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(line for line in lines if line)


def chunk_text(
    text: str,
    max_chars: int = 1200,
    overlap: int = 160,
    max_chunks: int = MAX_DOCUMENT_CHUNKS,
) -> list[str]:
    normalized = normalize_text(text)
    if not normalized:
        return []
    max_chars = min(max_chars, MAX_EMBEDDING_INPUT_CHARS)
    if len(normalized) <= max_chars:
        return [normalized]

    def split(current_max_chars: int, current_overlap: int) -> list[str]:
        chunks: list[str] = []
        start = 0
        while start < len(normalized):
            end = min(start + current_max_chars, len(normalized))
            chunks.append(normalized[start:end])
            if end == len(normalized):
                break
            start = end - min(current_overlap, current_max_chars - 1)
        return chunks

    chunks = split(max_chars, overlap)
    if len(chunks) <= max_chunks:
        return chunks

    # Long runbooks should still be indexed within the demo's fixed embedding budget.
    # Use a 1-character overlap so the effective step stays at max_chars - 1.
    chunks = split(max_chars, 1)
    if len(chunks) <= max_chunks:
        return chunks

    # Use the largest provider-safe chunk without overlap to minimize the number
    # of Embedding and database requests for large files.
    return split(MAX_EMBEDDING_INPUT_CHARS, 0)
