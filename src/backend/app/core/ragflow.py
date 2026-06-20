"""RAGFlow REST API client.

Wraps the RAGFlow document-parsing HTTP API behind async methods.
Connection parameters are read from ``app.config.settings`` so a
zero-argument constructor gives a fully-configured client.
"""

from pathlib import Path

import httpx

from app.config import settings


class RAGFlowClient:
    """Async HTTP client for the RAGFlow document-parsing API."""

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        self.base_url = base_url or settings.ragflow_api_url
        self.api_key = api_key or settings.ragflow_api_key
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Lazily create (or return) the underlying httpx.AsyncClient."""
        if self._client is None:
            headers: dict[str, str] = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(60.0),
                headers=headers,
            )
        return self._client

    async def parse_document(self, file_path: str, file_name: str) -> str:
        """Submit a document to RAGFlow for parsing.

        Returns the ``task_id`` (a string) that can be used to poll for
        the result via :meth:`get_result`.
        """
        client = await self._get_client()
        with open(file_path, "rb") as f:
            response = await client.post(
                "/api/v1/document/parse",
                files={"file": (file_name, f)},
            )
        response.raise_for_status()
        data = response.json()
        if data.get("code") != 0:
            raise RuntimeError(
                f"RAGFlow parse error: {data.get('message', 'unknown')}"
            )
        return data["data"]["id"]

    async def get_result(self, task_id: str) -> dict:
        """Retrieve the parse result for a previously submitted document."""
        client = await self._get_client()
        response = await client.get(f"/api/v1/document/{task_id}")
        response.raise_for_status()
        data = response.json()
        if data.get("code") != 0:
            raise RuntimeError(
                f"RAGFlow result error: {data.get('message', 'unknown')}"
            )
        return data["data"]

    async def close(self) -> None:
        """Close the underlying HTTP client and release connections."""
        if self._client:
            await self._client.aclose()
            self._client = None


# ---------------------------------------------------------------------------
# Global singleton
# ---------------------------------------------------------------------------

ragflow_client = RAGFlowClient()
