from types import SimpleNamespace

import pytest

import app.supabase_repo as repo_module
from app.settings import RuntimeSettings


class FakeTable:
    def __init__(
        self,
        name: str,
        inserts: list[tuple[str, object]],
        updates: list[tuple[str, object, str, str]],
    ):
        self.name = name
        self.inserts = inserts
        self.updates = updates
        self.update_payload = None
        self.filter_column = None
        self.filter_value = None

    def insert(self, payload):
        self.inserts.append((self.name, payload))
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def eq(self, column: str, value: str):
        self.filter_column = column
        self.filter_value = value
        return self

    def execute(self):
        if self.name == "documents":
            if self.update_payload is not None:
                self.updates.append(
                    (self.name, self.update_payload, self.filter_column, self.filter_value)
                )
                return SimpleNamespace(data=[])
            return SimpleNamespace(data=[{"id": "document-1"}])
        return SimpleNamespace(data=[])


class FakeClient:
    def __init__(self):
        self.inserts: list[tuple[str, object]] = []
        self.updates: list[tuple[str, object, str, str]] = []

    def table(self, name: str):
        return FakeTable(name, self.inserts, self.updates)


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

    repo = repo_module.SupabaseRepo(settings)
    result = await repo.create_document(
        title="Large document",
        file_name="large.md",
        file_type="md",
        tags=[],
    )
    await repo.save_document_chunks("document-1", chunks, embeddings)

    chunk_batches = [payload for name, payload in client.inserts if name == "document_chunks"]
    document_insert = next(payload for name, payload in client.inserts if name == "documents")
    assert document_insert["status"] == "processing"
    assert document_insert["chunk_count"] == 0
    assert [len(batch) for batch in chunk_batches] == [20, 20, 5]
    assert [row["chunk_index"] for batch in chunk_batches for row in batch] == list(range(45))
    assert result["chunk_count"] == 0
    assert client.updates[-1][1]["status"] == "indexed"
    assert client.updates[-1][1]["chunk_count"] == 45
    assert client.updates[-1][2:] == ("id", "document-1")
