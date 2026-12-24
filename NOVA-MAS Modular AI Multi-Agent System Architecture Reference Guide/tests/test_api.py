from fastapi.testclient import TestClient

from backend.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_homepage_serves_frontend() -> None:
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "NOVA — AI workspace" in response.text


def test_chat_requires_api_key_when_not_configured(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with TestClient(app) as client:
        response = client.post("/chat", json={"query": "Explain async Python"})

    assert response.status_code == 503
    assert response.json()["detail"] == "Set OPENAI_API_KEY to enable chat."


def test_chat_validates_empty_query() -> None:
    with TestClient(app) as client:
        response = client.post("/chat", json={"query": ""})

    assert response.status_code == 422


def test_profile_requires_authentication() -> None:
    with TestClient(app) as client:
        response = client.get("/profile")

    assert response.status_code == 401
