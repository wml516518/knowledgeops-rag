from types import SimpleNamespace

import pytest

import app.supabase_repo as repo_module
from app.settings import RuntimeSettings


class RpcCall:
    def __init__(self, name, params, result=None, error=None):
        self.name = name
        self.params = params
        self.result = result or []
        self.error = error

    def execute(self):
        if self.error:
            raise self.error
        return SimpleNamespace(data=self.result)


class FakeClient:
    def __init__(self, calls):
        self.calls = calls

    def rpc(self, name, params):
        call = self.calls.pop(0)
        assert call.name == name
        assert call.params == params
        return call


def settings():
    return RuntimeSettings(
        embedding_base_url="https://embed.example/v1", embedding_model="embed",
        embedding_dimensions=3, chat_base_url="https://chat.example/v1", chat_model="chat",
        supabase_url="https://project.supabase.co", supabase_service_role_key="service-role",
    )


def install_client(monkeypatch, calls):
    monkeypatch.setattr(repo_module, "create_client", lambda *_: FakeClient(calls))


@pytest.mark.asyncio
async def test_hybrid_retrieval_sends_question_text(monkeypatch):
    params = {"query_embedding": [0.1, 0.2], "query_text": "HTTP 502",
              "match_count": 5, "similarity_threshold": 0.2,
              "expected_embedding_model": "embed", "expected_embedding_dimensions": 3}
    install_client(monkeypatch, [RpcCall("match_document_chunks_hybrid_v2", params, [{"chunk_id": "c"}])])

    rows = await repo_module.SupabaseRepo(settings()).match_chunks(
        [0.1, 0.2], query_text="HTTP 502", match_count=5, similarity_threshold=0.2
    )

    assert rows == [{"chunk_id": "c"}]
