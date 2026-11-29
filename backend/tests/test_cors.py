from fastapi.testclient import TestClient

from app.main import create_app


def test_same_origin_frontend_gets_cors_headers_on_unhandled_errors():
    app = create_app()

    @app.app.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/boom", headers={"Origin": "https://wml.ailoong.net.cn"})

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "https://wml.ailoong.net.cn"
