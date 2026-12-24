import asyncio
import json

import httpx
import pytest

from backend.services.llm_client import (
    FallbackModelClient,
    GeminiModelClient,
    ModelProviderError,
)


def test_gemini_client_sends_prompt_and_parses_text() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "test-key"
        assert request.url.path.endswith("/models/gemini-2.5-flash:generateContent")
        payload = json.loads(request.content)
        assert payload["systemInstruction"]["parts"][0]["text"] == "Be concise."
        assert payload["contents"][0]["parts"][0]["text"] == "Hello"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "Hi"}, {"text": "there"}]}}
                ]
            },
        )

    async def run() -> None:
        http_client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        model = GeminiModelClient("test-key", "gemini-2.5-flash", http_client)
        try:
            assert await model.generate("Be concise.", "Hello") == "Hi\nthere"
        finally:
            await http_client.aclose()

    asyncio.run(run())


def test_gemini_client_surfaces_provider_status_without_response_body() -> None:
    async def run() -> None:
        http_client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(429))
        )
        model = GeminiModelClient("test-key", "gemini-2.5-flash", http_client)
        try:
            with pytest.raises(ModelProviderError) as error:
                await model.generate("Instructions", "Prompt")
            assert error.value.provider == "gemini"
            assert error.value.status_code == 429
            assert "test-key" not in str(error.value)
        finally:
            await http_client.aclose()

    asyncio.run(run())


def test_fallback_model_client_uses_openai_after_gemini_failure() -> None:
    class FailingClient:
        async def generate(self, instructions: str, prompt: str) -> str:
            raise ModelProviderError("gemini", 503)

        async def close(self) -> None:
            return None

    class WorkingClient:
        async def generate(self, instructions: str, prompt: str) -> str:
            return "OpenAI fallback response"

        async def close(self) -> None:
            return None

    result = asyncio.run(
        FallbackModelClient(FailingClient(), WorkingClient()).generate(
            "Instructions",
            "Prompt",
        )
    )
    assert result == "OpenAI fallback response"
