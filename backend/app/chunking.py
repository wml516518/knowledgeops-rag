def normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(line for line in lines if line)


def chunk_text(
    text: str, max_chars: int = 1200, overlap: int = 160, max_chunks: int = 80
) -> list[str]:
    normalized = normalize_text(text)
    if not normalized:
        return []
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
            start = max(0, end - current_overlap)
        return chunks

    chunks = split(max_chars, overlap)
    if len(chunks) <= max_chunks:
        return chunks

    # A public demo must remain bounded, but long runbooks should not be rejected.
    # First reduce redundant overlap, then expand chunk size within provider limits.
    overlap = max(1, min(overlap, max_chars // 10))
    chunks = split(max_chars, overlap)
    if len(chunks) <= max_chunks:
        return chunks

    target_steps = max(2, max_chunks + 1)
    step = max(1, (len(normalized) + target_steps - 1) // target_steps)
    return split(min(step + overlap, len(normalized)), overlap)
