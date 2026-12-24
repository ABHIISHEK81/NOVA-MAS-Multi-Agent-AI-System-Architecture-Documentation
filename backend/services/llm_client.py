import logging
from typing import Protocol
from urllib.parse import quote

import httpx
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    AuthenticationError,
    RateLimitError,
)

logger = logging.getLogger(__name__)


class ModelProviderError(Exception):
    def __init__(self, provider: str, status_code: int | None) -> None:
        self.provider = provider
        self.status_code = status_code
        super().__init__(f"{provider} request failed")


class ModelClient(Protocol):
    async def generate(self, instructions: str, prompt: str) -> str: ...

    async def close(self) -> None: ...


class GeminiModelClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.client = client or httpx.AsyncClient(timeout=60)
        self._owns_client = client is None

    async def generate(self, instructions: str, prompt: str) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{quote(self.model, safe='-')}:generateContent"
        )
        try:
            response = await self.client.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json={
                    "systemInstruction": {"parts": [{"text": instructions}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                },
            )
        except httpx.RequestError as exc:
            raise ModelProviderError("gemini", None) from exc

        if response.status_code >= 400:
            raise ModelProviderError("gemini", response.status_code)
        try:
            data = response.json()
            parts = data["candidates"][0]["content"]["parts"]
            content = "\n".join(
                part["text"] for part in parts if isinstance(part.get("text"), str)
            ).strip()
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ModelProviderError("gemini", response.status_code) from exc
        if not content:
            raise ModelProviderError("gemini", response.status_code)
        return content

    async def close(self) -> None:
        if self._owns_client:
            await self.client.aclose()


class OpenAIModelClient:
    def __init__(self, api_key: str, model: str) -> None:
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def generate(self, instructions: str, prompt: str) -> str:
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": prompt},
                ],
            )
        except AuthenticationError as exc:
            raise ModelProviderError("openai", 401) from exc
        except RateLimitError as exc:
            raise ModelProviderError("openai", 429) from exc
        except APIConnectionError as exc:
            raise ModelProviderError("openai", None) from exc
        except APIStatusError as exc:
            raise ModelProviderError("openai", exc.status_code) from exc

        content = response.choices[0].message.content
        if not content:
            raise ModelProviderError("openai", 502)
        return content

    async def close(self) -> None:
        await self.client.close()


class FallbackModelClient:
    def __init__(self, primary: ModelClient, fallback: ModelClient) -> None:
        self.primary = primary
        self.fallback = fallback

    async def generate(self, instructions: str, prompt: str) -> str:
        try:
            return await self.primary.generate(instructions, prompt)
        except ModelProviderError as exc:
            logger.warning(
                "Primary %s provider failed with status %s; trying configured fallback",
                exc.provider,
                exc.status_code,
            )
        return await self.fallback.generate(instructions, prompt)

    async def close(self) -> None:
        try:
            await self.primary.close()
        finally:
            await self.fallback.close()
