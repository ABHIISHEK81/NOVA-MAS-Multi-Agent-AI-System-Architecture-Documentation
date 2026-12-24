import asyncio

from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from backend.database import get_db
from backend.main import app, database_unavailable_handler
from backend.schemas.profile_schema import UserProfileUpdate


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


def test_auth_config_exposes_google_client_id_setting(monkeypatch) -> None:
    from backend.routes import auth

    monkeypatch.setattr(auth.settings, "google_client_id", "client-id.apps.googleusercontent.com")
    with TestClient(app) as client:
        response = client.get("/auth/config")

    assert response.status_code == 200
    assert response.json() == {"google_client_id": "client-id.apps.googleusercontent.com"}


def test_auth_session_is_empty_for_anonymous_user() -> None:
    with TestClient(app) as client:
        response = client.get("/auth/session")

    assert response.status_code == 200
    assert response.json() is None


def test_email_otp_reports_missing_secret_as_service_unavailable(monkeypatch) -> None:
    from backend.routes import auth

    monkeypatch.setattr(auth.settings, "otp_hash_secret", None)
    monkeypatch.setattr(auth.settings, "jwt_secret_key", None)
    with TestClient(app) as client:
        response = client.post(
            "/auth/otp/email/request",
            json={"email": "user@example.com"},
        )

    assert response.status_code == 503
    assert "OTP_HASH_SECRET" in response.json()["detail"]


def test_database_handler_does_not_expose_driver_error() -> None:
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/auth/google",
            "raw_path": b"/auth/google",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("127.0.0.1", 8000),
        }
    )
    driver_error = DBAPIError("connection failed", {}, Exception("private-driver-detail"))
    response = asyncio.run(database_unavailable_handler(request, driver_error))

    assert response.status_code == 503
    assert b"DATABASE_URL" in response.body
    assert b"private-driver-detail" not in response.body


def test_google_login_returns_service_unavailable_for_database_failure(monkeypatch) -> None:
    from backend.routes import auth

    class FailingSession:
        async def execute(self, *args, **kwargs):
            raise DBAPIError("connection failed", {}, Exception("driver detail"))

    async def valid_google_claims(credential: str) -> dict:
        return {
            "sub": "google-user-id",
            "email": "user@example.com",
            "email_verified": True,
            "name": "Test User",
        }

    async def failing_session():
        yield FailingSession()

    monkeypatch.setattr(auth, "_google_claims", valid_google_claims)
    monkeypatch.setitem(app.dependency_overrides, get_db, failing_session)
    with TestClient(app) as client:
        response = client.post(
            "/auth/google",
            json={"credential": "test-google-credential-at-least-twenty"},
        )

    assert response.status_code == 503
    assert "DATABASE_URL" in response.json()["detail"]


def test_profile_background_categories_are_accepted() -> None:
    for background in ("professional", "student", "learner", "skill_seeker"):
        profile = UserProfileUpdate(background_type=background)
        assert profile.background_type.value == background


def test_chat_requires_api_key_when_not_configured(monkeypatch) -> None:
    from backend.main import settings

    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "openai_api_key", None)

    with TestClient(app) as client:
        response = client.post("/chat", json={"query": "Explain async Python"})

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Set GEMINI_API_KEY to enable chat; OPENAI_API_KEY can be configured as a fallback."
    )


def test_chat_uses_configured_gemini_model_without_external_call(monkeypatch) -> None:
    from pydantic import SecretStr

    import backend.main as main

    class FakeGeminiClient:
        def __init__(self, api_key: str, model: str) -> None:
            assert api_key == "test-key"
            assert model == "gemini-2.5-flash"

        async def generate(self, instructions: str, prompt: str) -> str:
            if "website builder" in instructions:
                return "<!doctype html><html><head></head><body>Preview</body></html>"
            return "Gemini test response"

        async def close(self) -> None:
            return None

    monkeypatch.setattr(main.settings, "gemini_api_key", SecretStr("test-key"))
    monkeypatch.setattr(main.settings, "openai_api_key", None)
    monkeypatch.setattr(main, "GeminiModelClient", FakeGeminiClient)

    with TestClient(app) as client:
        response = client.post("/chat", json={"query": "Summarize a topic"})
        build_response = client.post(
            "/chat",
            json={"query": "Make a bakery website", "mode": "build"},
        )

    assert response.status_code == 200
    assert response.json()["answer"] == "Gemini test response"
    assert response.json()["agent"] == "research"
    assert build_response.status_code == 200
    assert build_response.json()["agent"] == "builder"
    assert build_response.json()["artifact"]["kind"] == "website"


def test_chat_validates_empty_query() -> None:
    with TestClient(app) as client:
        response = client.post("/chat", json={"query": ""})

    assert response.status_code == 422


def test_profile_requires_authentication() -> None:
    with TestClient(app) as client:
        response = client.get("/profile")

    assert response.status_code == 401
