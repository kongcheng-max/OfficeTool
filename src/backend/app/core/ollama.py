import json
from typing import AsyncIterator

import httpx

from app.config import settings


class OllamaClient:
    """HTTP client wrapper for Ollama chat API with sync and streaming support."""

    def __init__(self, base_url: str | None = None, model: str | None = None):
        self.base_url = base_url or settings.ollama_base_url
        self.model = model or settings.ollama_model
        self.temperature = settings.ollama_temperature
        self.max_tokens = settings.ollama_max_tokens
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0))

    async def chat(self, prompt: str, system: str | None = None, temperature: float | None = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        effective_temperature = temperature if temperature is not None else self.temperature
        resp = await self._client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": effective_temperature, "num_predict": self.max_tokens},
            },
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]

    async def chat_stream(self, prompt: str, system: str | None = None, temperature: float | None = None) -> AsyncIterator[str]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        effective_temperature = temperature if temperature is not None else self.temperature
        req = httpx.Request(
            "POST",
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": True,
                "options": {"temperature": effective_temperature, "num_predict": self.max_tokens},
            },
        )
        resp = await self._client.send(req, stream=True)
        resp.raise_for_status()
        async for line in resp.aiter_lines():
            if line:
                try:
                    data = json.loads(line)
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
                    if data.get("done"):
                        break
                except json.JSONDecodeError:
                    continue

    async def close(self):
        await self._client.aclose()
