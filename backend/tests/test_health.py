from fastapi.testclient import TestClient

import app.main as main_module
from app.embeddings import EmbeddingConfigError
from app.main import app
from app.settings import RuntimeSettings, Settings, get_settings

UPDATED_SETTINGS = {
    "embedding_base_url": "https://embedding.example.com/v1",
    "embedding_model": "embedding-next",
    "embedding_dimensions": 768,
    "chat_base_url": "https://chat.example.com/v1",
    "chat_model": "chat-next",
}
ADMIN_HEADERS = {"X-Settings-Password": "test-password"}


class FakeRuntimeSettingsRepo:
    stored: dict | None = None

    def __init__(self, settings):
        pass

    async def get_runtime_settings(self):
        return self.stored

    async def save_runtime_settings(self, settings):
        type(self).stored = settings.copy()


class FakeEmbeddingClient:
    def __init__(self, settings):
        self.settings = settings

    async def embed_texts(self, texts):
        assert self.settings.embedding_model == UPDATED_SETTINGS["embedding_model"]
        return [[0.0] for _ in texts]


class FailingEmbeddingClient:
    def __init__(self, settings):
        pass

    async def embed_texts(self, texts):
        raise RuntimeError("offline")


def configure_runtime_test(monkeypatch):
    monkeypatch.setenv("SETTINGS_ADMIN_PASSWORD", "test-password")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    get_settings.cache_clear()
    FakeRuntimeSettingsRepo.stored = None


def test_health_returns_model_and_embedding_settings():
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "chat_model": "deepseek-V4-flash",
        "embedding_model": "text-embedding-v3",
        "embedding_dimensions": 1024,
    }


def test_runtime_settings_are_persisted_and_reloaded(monkeypatch):
    configure_runtime_test(monkeypatch)
    original_client = main_module.EmbeddingClient
    original_repo = main_module.SupabaseRepo
    main_module.EmbeddingClient = FakeEmbeddingClient
    main_module.SupabaseRepo = FakeRuntimeSettingsRepo
    try:
        client = TestClient(main_module.create_app())

        response = client.put("/api/settings", json=UPDATED_SETTINGS, headers=ADMIN_HEADERS)

        assert response.status_code == 200
        assert response.json() == UPDATED_SETTINGS
        assert FakeRuntimeSettingsRepo.stored == UPDATED_SETTINGS

        health = client.get("/api/health").json()
        assert health["chat_model"] == "chat-next"
        assert health["embedding_model"] == "embedding-next"

        reloaded_client = TestClient(main_module.create_app())
        assert reloaded_client.get("/api/settings").json() == UPDATED_SETTINGS
    finally:
        main_module.EmbeddingClient = original_client
        main_module.SupabaseRepo = original_repo
        get_settings.cache_clear()


def test_runtime_settings_reject_missing_or_invalid_password(monkeypatch):
    configure_runtime_test(monkeypatch)
    original_client = main_module.EmbeddingClient
    main_module.EmbeddingClient = FailingEmbeddingClient
    try:
        client = TestClient(main_module.create_app())

        missing = client.put("/api/settings", json=UPDATED_SETTINGS)
        invalid = client.put(
            "/api/settings",
            json=UPDATED_SETTINGS,
            headers={"X-Settings-Password": "wrong-password"},
        )

        assert missing.status_code == 401
        assert invalid.status_code == 401
    finally:
        main_module.EmbeddingClient = original_client
        get_settings.cache_clear()


def test_runtime_settings_rejects_unavailable_embedding_service(monkeypatch):
    configure_runtime_test(monkeypatch)
    original_client = main_module.EmbeddingClient
    original_repo = main_module.SupabaseRepo
    main_module.EmbeddingClient = FailingEmbeddingClient
    main_module.SupabaseRepo = FakeRuntimeSettingsRepo
    try:
        client = TestClient(main_module.create_app())
        response = client.put("/api/settings", json=UPDATED_SETTINGS, headers=ADMIN_HEADERS)

        assert response.status_code == 503
        assert FakeRuntimeSettingsRepo.stored is None
    finally:
        main_module.EmbeddingClient = original_client
        main_module.SupabaseRepo = original_repo
        get_settings.cache_clear()


class RejectedEmbeddingClient:
    def __init__(self, settings):
        pass

    async def embed_texts(self, texts):
        raise EmbeddingConfigError("embedding_api_key_rejected", 401)


def test_runtime_settings_returns_safe_embedding_failure_reason(monkeypatch):
    configure_runtime_test(monkeypatch)
    original_client = main_module.EmbeddingClient
    original_repo = main_module.SupabaseRepo
    main_module.EmbeddingClient = RejectedEmbeddingClient
    main_module.SupabaseRepo = FakeRuntimeSettingsRepo
    try:
        client = TestClient(main_module.create_app())
        response = client.put("/api/settings", json=UPDATED_SETTINGS, headers=ADMIN_HEADERS)

        assert response.status_code == 503
        assert response.json()["detail"] == "embedding_api_key_rejected"
        assert FakeRuntimeSettingsRepo.stored is None
    finally:
        main_module.EmbeddingClient = original_client
        main_module.SupabaseRepo = original_repo
        get_settings.cache_clear()


def test_legacy_environment_names_remain_supported(monkeypatch):
    for name in (
        "CHAT_API_KEY",
        "CHAT_BASE_URL",
        "CHAT_MODEL",
        "EMBEDDING_API_KEY",
        "EMBEDDING_BASE_URL",
        "EMBEDDING_MODEL",
        "EMBEDDING_DIMENSIONS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "legacy-chat-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://chat.example.com/v1")
    monkeypatch.setenv("OPENAI_MODEL", "legacy-chat")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "legacy-embedding-key")
    monkeypatch.setenv("DASHSCOPE_BASE_URL", "https://embedding.example.com/v1")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_MODEL", "legacy-embedding")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_DIMENSIONS", "768")

    settings = Settings(_env_file=None)

    assert settings.chat_api_key == "legacy-chat-key"
    assert settings.chat_base_url == "https://chat.example.com/v1"
    assert settings.chat_model == "legacy-chat"
    assert settings.embedding_api_key == "legacy-embedding-key"
    assert settings.embedding_base_url == "https://embedding.example.com/v1"
    assert settings.embedding_model == "legacy-embedding"
    assert settings.embedding_dimensions == 768


def test_upload_queues_document_before_embedding(monkeypatch):
    import app.main as main

    events = []

    class SuccessfulEmbeddings:
        def __init__(self, settings):
            pass

        async def embed_texts(self, texts):
            events.append("embedding")
            return [[0.1, 0.2, 0.3] for _ in texts]

    class UploadRepo:
        saved_chunks: list[str] = []

        def __init__(self, settings):
            pass

        async def create_document(self, **payload):
            return {
                "id": "document-queued",
                **payload,
                "status": "processing",
                "chunk_count": 0,
            }

        async def save_document_chunks(self, document_id, chunks, embeddings):
            type(self).saved_chunks = chunks

        async def update_document_status(self, document_id, status):
            raise AssertionError("successful indexing should not mark the document failed")

    monkeypatch.setattr(main, "EmbeddingClient", lambda runtime: SuccessfulEmbeddings(runtime))
    monkeypatch.setattr(main, "SupabaseRepo", UploadRepo)
    app = main.create_app()

    async def observe_response(scope, receive, send):
        async def observed_send(message):
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                events.append("response sent")

        await app(scope, receive, observed_send)

    api_client = TestClient(observe_response)
    response = api_client.post(
        "/api/documents",
        files={"file": ("doc.md", "valid text", "text/markdown")},
    )

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    assert response.json()["chunk_count"] == 0
    assert events == ["response sent", "embedding"]
    assert UploadRepo.saved_chunks == ["valid text"]


def test_upload_marks_background_embedding_failure(monkeypatch):
    import app.main as main

    class FailingEmbeddings:
        def __init__(self, settings):
            pass

        async def embed_texts(self, texts):
            raise EmbeddingConfigError("embedding_invalid_request", 400)

    class UploadRepo:
        final_status = None

        def __init__(self, settings):
            pass

        async def create_document(self, **payload):
            return {
                "id": "document-failed",
                **payload,
                "status": "processing",
                "chunk_count": 0,
            }

        async def update_document_status(self, document_id, status):
            type(self).final_status = status

        async def save_document_chunks(self, document_id, chunks, embeddings):
            raise AssertionError("failed embeddings must not be persisted")

    monkeypatch.setattr(main, "EmbeddingClient", lambda runtime: FailingEmbeddings(runtime))
    monkeypatch.setattr(main, "SupabaseRepo", UploadRepo)
    api_client = TestClient(main.create_app())
    response = api_client.post(
        "/api/documents",
        files={"file": ("doc.md", "valid text", "text/markdown")},
    )

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    assert UploadRepo.final_status == "failed"


def test_embeddings_are_sent_in_provider_batches(monkeypatch):
    import app.embeddings as embeddings_module

    requests: list[list[str]] = []

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            batch = requests[-1]
            offset = sum(len(item) for item in requests[:-1])
            return {"data": [{"embedding": [float(offset + index)]} for index, _ in enumerate(batch)]}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            requests.append(json["input"])
            return FakeResponse()

    monkeypatch.setattr(embeddings_module.httpx, "AsyncClient", FakeAsyncClient)
    settings = RuntimeSettings(
        embedding_api_key="test-key",
        embedding_base_url="https://embedding.example.com",
        embedding_model="text-embedding-v3",
        embedding_dimensions=1024,
    )

    import asyncio

    async def run():
        return await embeddings_module.EmbeddingClient(settings).embed_texts([str(i) for i in range(35)])

    result = asyncio.run(run())

    assert [len(batch) for batch in requests] == [10, 10, 10, 5]
    assert result == [[float(i)] for i in range(35)]


def test_embedding_batches_use_bounded_concurrency(monkeypatch):
    import asyncio

    import app.embeddings as embeddings_module

    active = 0
    max_active = 0

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"embedding": [1.0]} for _ in range(10)]}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            nonlocal active, max_active
            active += 1
            max_active = max(max_active, active)
            await asyncio.sleep(0.01)
            active -= 1
            return FakeResponse()

    monkeypatch.setattr(embeddings_module.httpx, "AsyncClient", FakeAsyncClient)
    settings = RuntimeSettings(
        embedding_api_key="test-key",
        embedding_base_url="https://embedding.example.com",
        embedding_model="text-embedding-v3",
        embedding_dimensions=1024,
    )

    async def run():
        return await embeddings_module.EmbeddingClient(settings).embed_texts(
            [str(index) for index in range(40)]
        )

    result = asyncio.run(run())

    assert 1 < max_active <= 2
    assert len(result) == 40


def test_rate_limited_embedding_batch_is_retried(monkeypatch):
    import asyncio

    import app.embeddings as embeddings_module

    attempts = 0
    delays: list[float] = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            nonlocal attempts
            attempts += 1
            request = embeddings_module.httpx.Request("POST", url)
            if attempts == 1:
                return embeddings_module.httpx.Response(
                    429,
                    request=request,
                    json={"error": {"code": "Throttling.RateQuota", "message": "Too many requests."}},
                )
            return embeddings_module.httpx.Response(
                200,
                request=request,
                json={"data": [{"embedding": [1.0]} for _ in json["input"]]},
            )

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(embeddings_module.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(embeddings_module.asyncio, "sleep", fake_sleep)
    settings = RuntimeSettings(
        embedding_api_key="test-key",
        embedding_base_url="https://embedding.example.com",
        embedding_model="text-embedding-v3",
        embedding_dimensions=1024,
    )

    result = asyncio.run(
        embeddings_module.EmbeddingClient(settings).embed_texts([str(index) for index in range(10)])
    )

    assert attempts == 2
    assert delays == [1.0]
    assert len(result) == 10


def test_exhausted_embedding_quota_is_not_retried(monkeypatch):
    import asyncio

    import pytest

    import app.embeddings as embeddings_module

    attempts = 0

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            nonlocal attempts
            attempts += 1
            request = embeddings_module.httpx.Request("POST", url)
            return embeddings_module.httpx.Response(
                429,
                request=request,
                json={
                    "error": {
                        "code": "Throttling.AllocationQuota",
                        "message": "Insufficient quota.",
                    }
                },
            )

    monkeypatch.setattr(embeddings_module.httpx, "AsyncClient", FakeAsyncClient)
    settings = RuntimeSettings(
        embedding_api_key="test-key",
        embedding_base_url="https://embedding.example.com",
        embedding_model="text-embedding-v3",
        embedding_dimensions=1024,
    )

    with pytest.raises(EmbeddingConfigError) as exc_info:
        asyncio.run(embeddings_module.EmbeddingClient(settings).embed_texts(["text"]))

    assert attempts == 1
    assert exc_info.value.reason == "embedding_quota_exhausted"
