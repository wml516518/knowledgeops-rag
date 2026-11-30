from types import SimpleNamespace

import pytest

import app.supabase_repo as repo_module
from app.settings import RuntimeSettings


class FakeTable:
    def __init__(self, name: str, inserts: list[tuple[str, object]]):
        self.name = name
        self.inserts = inserts

    def insert(self, payload):
        self.inserts.append((self.name, payload))
        return self

    def execute(self):
        if self.name == "documents":
            return SimpleNamespace(data=[{"id": "document-1"}])
        return SimpleNamespace(data=[])


class FakeClient:
    def __init__(self):
        self.inserts: list[tuple[str, object]] = []

    def table(self, name: str):
        return FakeTable(name, self.inserts)


@pytest.mark.asyncio
async def test_document_chunks_are_inserted_in_bounded_batches(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(repo_module, "create_client", lambda *_: client)
    settings = RuntimeSettings(
        embedding_model="embedding",
        embedding_dimensions=3,
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="service-role",
    )
    chunks = [f"chunk-{index}" for index in range(45)]
    embeddings = [[float(index), 0.0, 0.0] for index in range(45)]

    result = await repo_module.SupabaseRepo(settings).create_document_with_chunks(
        title="Large document",
        file_name="large.md",
        file_type="md",
        tags=[],
        chunks=chunks,
        embeddings=embeddings,
    )

    chunk_batches = [payload for name, payload in client.inserts if name == "document_chunks"]
    assert [len(batch) for batch in chunk_batches] == [20, 20, 5]
    assert [row["chunk_index"] for batch in chunk_batches for row in batch] == list(range(45))
    assert result["chunk_count"] == 45
