from app.chunking import (
    MAX_DOCUMENT_CHUNKS,
    MAX_EMBEDDING_INPUT_CHARS,
    MAX_UPLOAD_BYTES,
    chunk_text,
)


def test_chunk_text_removes_blank_chunks():
    chunks = chunk_text("First paragraph.\n\n\nSecond paragraph.", max_chars=80, overlap=10)

    assert chunks == ["First paragraph.\nSecond paragraph."]


def test_chunk_text_splits_long_text_with_overlap():
    text = "A" * 120 + "B" * 120

    chunks = chunk_text(text, max_chars=100, overlap=20)

    assert len(chunks) == 3
    assert chunks[0] == "A" * 100
    assert chunks[1].startswith("A" * 20)
    assert chunks[2].endswith("B" * 80)


def test_oversized_long_text_is_chunked_adaptively_to_demo_limit():
    text = ("这段文档解释了部署、日志、环境变量和启动检查。" * 10 + "\n") * 150

    chunks = chunk_text(text, max_chars=1200, overlap=160, max_chunks=80)

    assert 1 <= len(chunks) <= 80
    assert all(len(chunk) <= 1200 for chunk in chunks)
    assert all(bool(chunk.strip()) for chunk in chunks)


def test_provider_fallback_chunks_remain_within_embedding_token_budget():
    text = "".join(f"部署文档第{i}段。检查日志、启动命令、端口和环境变量。" for i in range(30000))

    chunks = chunk_text(text, max_chars=1200, overlap=160, max_chunks=240)

    assert len(chunks) <= 240
    assert all(bool(chunk.strip()) for chunk in chunks)
    assert max(len(chunk) for chunk in chunks) <= 6000


def test_chunking_expands_past_target_count_to_respect_provider_budget():
    text = "".join(f"部署文档第{i}段。检查日志、启动命令、端口和环境变量。" for i in range(13000))

    chunks = chunk_text(text, max_chars=1200, overlap=160, max_chunks=60)

    assert len(chunks) > 60
    assert max(len(chunk) for chunk in chunks) <= MAX_EMBEDDING_INPUT_CHARS
    assert "".join(chunks) == text


def test_document_chunk_limit_covers_the_supported_file_size():
    assert MAX_DOCUMENT_CHUNKS >= (
        MAX_UPLOAD_BYTES + MAX_EMBEDDING_INPUT_CHARS - 1
    ) // MAX_EMBEDDING_INPUT_CHARS
