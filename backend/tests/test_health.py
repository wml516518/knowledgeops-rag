from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_model_and_embedding_settings():
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "chat_model": "deepseek-V4-flash",
        "embedding_model": "text-embedding-v4",
        "embedding_dimensions": 1024,
    }


def test_runtime_settings_round_trip(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    from fastapi.testclient import TestClient

    from app.main import create_app

    class FakeEmbeddingClient:
        def __init__(self, settings):
            assert settings.embedding_model == "embedding-next"

        async def embed_texts(self, texts):
            return [[0.0] for _ in texts]

    import app.main as main_module

    original_client = main_module.EmbeddingClient
    main_module.EmbeddingClient = FakeEmbeddingClient
    try:
        client = TestClient(create_app())
        updated = {
            "embedding_base_url": "https://embedding.example.com/v1",
            "embedding_model": "embedding-next",
            "embedding_dimensions": 768,
            "chat_base_url": "https://chat.example.com/v1",
            "chat_model": "chat-next",
        }

        response = client.put("/api/settings", json=updated)

        assert response.status_code == 200
        assert response.json() == updated
        persisted = (tmp_path / "runtime_settings.json").read_text()
        assert "EMBEDDING_MODEL=embedding-next" in persisted
        assert "API_KEY" not in persisted

        health = client.get("/api/health").json()
        assert health["chat_model"] == "chat-next"
        assert health["embedding_model"] == "embedding-next"
    finally:
        main_module.EmbeddingClient = original_client


def test_runtime_settings_rejects_unavailable_embedding_service(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    from fastapi.testclient import TestClient

    from app.main import create_app

    class FailingEmbeddingClient:
        def __init__(self, settings):
            pass

        async def embed_texts(self, texts):
            raise RuntimeError("offline")

    import app.main as main_module

    original_client = main_module.EmbeddingClient
    main_module.EmbeddingClient = FailingEmbeddingClient
    try:
        client = TestClient(create_app())
        response = client.put("/api/settings", json={
            "embedding_base_url": "https://embedding.example.com/v1",
            "embedding_model": "embedding-next",
            "embedding_dimensions": 768,
            "chat_base_url": "https://chat.example.com/v1",
            "chat_model": "chat-next",
        })

        assert response.status_code == 503
        assert not (tmp_path / "runtime_settings.json").exists()
    finally:
        main_module.EmbeddingClient = original_client
