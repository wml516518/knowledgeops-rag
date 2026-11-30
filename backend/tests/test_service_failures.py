from fastapi.testclient import TestClient

from app.main import create_app


def test_documents_do_not_disguise_database_failures_as_demo_data():
    client = TestClient(create_app(), raise_server_exceptions=False)

    response = client.get("/api/documents")

    assert response.status_code == 503
    assert response.json()["detail"] == "document_library_unavailable"


def test_ask_does_not_disguise_rag_failures_as_a_grounded_answer():
    client = TestClient(create_app(), raise_server_exceptions=False)

    response = client.post("/api/ask", json={"question": "How do I recover a failed deploy?"})

    assert response.status_code == 503
    assert response.json()["detail"] == "rag_service_unavailable"
