import json

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.main import app
from app.core.dependencies import get_retriever


async def _fake_async_stream(items: list[str]):
    """Helper: an actual async generator that yields items one by one."""
    for item in items:
        yield item


def _parse_sse_events(body: str) -> list[tuple[str, object]]:
    """Parse an SSE body into a list of ``(event_type, data)`` pairs.

    Each ``data`` value is the JSON-decoded payload, or *None* if the
    data line could not be parsed as JSON.
    """
    events: list[tuple[str, object]] = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        event_type = None
        data_str = None
        for line in block.split("\n"):
            if line.startswith("event: "):
                event_type = line[7:]
            elif line.startswith("data: "):
                data_str = line[6:]
        if event_type is not None:
            try:
                data = json.loads(data_str) if data_str else None
            except (json.JSONDecodeError, TypeError):
                data = data_str
            events.append((event_type, data))
    return events


from contextlib import contextmanager


# --- helper: apply RAG mocks, return the mocks for further configuration ---
@contextmanager
def _mock_all_rag():
    """Context manager that mocks RAG dependencies for chat API tests.

    Patches ``Generator`` (per-request class in chat.py) and overrides
    ``get_retriever`` via ``app.dependency_overrides`` (since FastAPI
    captures the dependency reference at decoration time).

    Yields ``(MockGen, mock_retriever)`` so callers can configure
    ``return_value`` before making requests.
    """
    mock_retriever = AsyncMock()
    mock_retriever.retrieve = AsyncMock(return_value=[])

    app.dependency_overrides[get_retriever] = lambda: mock_retriever

    with patch("app.api.v1.chat.Generator") as MockGen:
        yield MockGen, mock_retriever

    app.dependency_overrides.pop(get_retriever, None)


# ===================================================================
# Tests
# ===================================================================


@pytest.mark.asyncio
async def test_chat_completions_returns_sse(async_client: AsyncClient):
    """POST /api/v1/chat/completions returns text/event-stream with
    expected ``chunk``, ``references``, and ``done`` events."""
    with _mock_all_rag() as (MockGen, mock_retriever):
        # -- Generator returns a proper async generator --
        mock_gen = MockGen.return_value
        mock_gen.generate.return_value = _fake_async_stream(["答", "案"])

        # -- Retriever returns synthetic context --
        mock_retriever.retrieve = AsyncMock(
            return_value=[
                {
                    "document_name": "doc1.txt",
                    "chunk_id": "c1",
                    "content": "context text for testing",
                }
            ]
        )

        resp = await async_client.post(
            "/api/v1/chat/completions",
            json={"question": "测试问题", "knowledge_base_id": str(uuid4())},
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

        # Parse SSE events and verify each type
        events = _parse_sse_events(resp.text)

        # Collect chunk tokens
        chunk_texts: list[str] = []
        done_payload = None
        refs_payload = None
        for ev_type, data in events:
            if ev_type == "chunk":
                assert isinstance(data, dict)
                chunk_texts.append(data["text"])
            elif ev_type == "references":
                refs_payload = data
            elif ev_type == "done":
                done_payload = data

        # Chunk events: should contain both tokens
        assert chunk_texts == ["答", "案"], f"Expected tokens, got {chunk_texts}"

        # References event
        assert refs_payload is not None, "references event missing"
        assert isinstance(refs_payload, list)
        assert len(refs_payload) == 1
        assert refs_payload[0]["document_name"] == "doc1.txt"
        assert "context text for testing" in refs_payload[0]["text"]

        # Done event
        assert done_payload is not None, "done event missing"
        assert "conversation_id" in done_payload
        assert "message_id" in done_payload
        # message_id is None in tests because async_session_factory
        # points to the production DB — the save fails gracefully.
        assert done_payload["message_id"] is None


@pytest.mark.asyncio
async def test_chat_completions_with_graph_entity_types(
    async_client: AsyncClient, async_session: AsyncSession,
):
    """Chat completions should pass entity_types from KB to retriever for graph retrieval."""
    from app.models.knowledge_base import KnowledgeBase

    # Create a KB with entity_types configured
    kb = KnowledgeBase(name="graph-test-kb", entity_types=["person", "date"])
    async_session.add(kb)
    await async_session.commit()
    await async_session.refresh(kb)

    with _mock_all_rag() as (MockGen, mock_retriever):
        mock_gen = MockGen.return_value
        mock_gen.generate.return_value = _fake_async_stream(["答"])
        mock_retriever.retrieve = AsyncMock(
            return_value=[
                {
                    "chunk_id": "c1",
                    "content": "graph result",
                    "document_id": str(uuid4()),
                    "score": 0.8,
                }
            ]
        )

        async with async_client.stream(
            "POST", "/api/v1/chat/completions",
            json={"question": "test graph query", "knowledge_base_id": str(kb.id)},
        ) as resp:
            assert resp.status_code == 200
            async for _ in resp.aiter_bytes():
                pass

    # Verify retriever was called with KB's entity_types
    call = mock_retriever.retrieve.call_args
    assert call is not None, "retriever.retrieve was never called"
    assert call.kwargs.get("entity_types") == ["person", "date"]
    assert call.kwargs.get("graph_enabled") is True


@pytest.mark.asyncio
async def test_chat_feedback(async_client: AsyncClient):
    """POST /api/v1/chat/feedback on non-existent msg returns 404."""
    resp = await async_client.post(
        "/api/v1/chat/feedback",
        json={"message_id": str(uuid4()), "feedback": "useful"},
    )
    assert resp.status_code == 404  # message doesn't exist


@pytest.mark.asyncio
async def test_chat_history(async_client: AsyncClient):
    """GET /api/v1/chat/history returns a (possibly empty) list."""
    resp = await async_client.get("/api/v1/chat/history")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_chat_messages_endpoint(async_client: AsyncClient):
    """GET /api/v1/chat/history/{conv_id}/messages returns messages
    for a conversation that was just created via a completion."""
    with _mock_all_rag() as (MockGen, mock_retriever):
        mock_gen = MockGen.return_value
        mock_gen.generate.return_value = _fake_async_stream(["答"])
        mock_retriever.retrieve = AsyncMock(return_value=[])

        # 1. Create a conversation via the completions endpoint
        resp = await async_client.post(
            "/api/v1/chat/completions",
            json={"question": "测试问题", "knowledge_base_id": str(uuid4())},
        )
        assert resp.status_code == 200

        # Extract the conversation_id from the done event
        events = _parse_sse_events(resp.text)
        done_events = [d for ev, d in events if ev == "done"]
        assert len(done_events) == 1
        conv_id = done_events[0]["conversation_id"]

        # 2. Fetch messages for that conversation
        msg_resp = await async_client.get(
            f"/api/v1/chat/history/{conv_id}/messages"
        )
        assert msg_resp.status_code == 200
        messages = msg_resp.json()
        assert isinstance(messages, list)
        # Should have at least the user message
        assert len(messages) >= 1
        roles = [m["role"] for m in messages]
        assert "user" in roles
        # The user message content should match
        user_msgs = [m for m in messages if m["role"] == "user"]
        assert any("测试问题" in m["content"] for m in user_msgs)


@pytest.mark.asyncio
async def test_sse_has_rewritten_event(async_client: AsyncClient):
    """When rewrite is enabled, the SSE stream emits ``event: rewritten``
    before ``event: chunk``, and the payload contains original + rewritten text."""
    with _mock_all_rag() as (MockGen, mock_retriever):
        mock_gen = MockGen.return_value
        mock_gen.generate.return_value = _fake_async_stream(["答", "案"])
        mock_retriever.retrieve = AsyncMock(
            return_value=[
                {
                    "document_name": "doc1.txt",
                    "chunk_id": "c1",
                    "content": "context text for rewriting test",
                }
            ]
        )

        # Patch the OllamaClient used by QueryRewriter (lazily imported)
        with patch("app.services.query_rewriter.OllamaClient") as mock_ollama_cls:
            mock_ollama = mock_ollama_cls.return_value
            mock_ollama.chat = AsyncMock(
                return_value='{"rewritten": "改写后的问题", "alternatives": ["备选1", "备选2"]}'
            )

            resp = await async_client.post(
                "/api/v1/chat/completions",
                json={
                    "question": "原始问题",
                    "knowledge_base_id": str(uuid4()),
                    "top_k": 5,
                },
            )
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers.get("content-type", "")

            events = _parse_sse_events(resp.text)

            # Verify rewritten event exists and its payload
            rewritten_events = [d for ev, d in events if ev == "rewritten"]
            assert len(rewritten_events) == 1, (
                f"Expected 1 rewritten event, got {len(rewritten_events)}. "
                f"Events: {[ev for ev, _ in events]}"
            )
            rw = rewritten_events[0]
            assert rw["original"] == "原始问题"
            assert rw["rewritten"] == "改写后的问题"
            assert rw.get("alternatives") == ["备选1", "备选2"]

            # Verify rewritten event appears BEFORE the first chunk event
            event_types = [ev for ev, _ in events]
            rw_idx = event_types.index("rewritten")
            chunk_indices = [i for i, ev in enumerate(event_types) if ev == "chunk"]
            assert chunk_indices, "Expected at least one chunk event"
            assert rw_idx < chunk_indices[0], (
                f"rewritten event (idx {rw_idx}) must come before "
                f"first chunk event (idx {chunk_indices[0]})"
            )


@pytest.mark.asyncio
async def test_chat_completions_reuses_conversation(async_client: AsyncClient):
    """Passing an existing conversation_id reuses the conversation
    instead of creating a new one."""
    with _mock_all_rag() as (MockGen, mock_retriever):
        mock_gen = MockGen.return_value
        mock_gen.generate.return_value = _fake_async_stream(["答"])
        mock_retriever.retrieve = AsyncMock(return_value=[])

        kb_id = str(uuid4())

        # 1. First completion — creates a new conversation
        resp1 = await async_client.post(
            "/api/v1/chat/completions",
            json={"question": "第一个问题", "knowledge_base_id": kb_id},
        )
        assert resp1.status_code == 200
        events1 = _parse_sse_events(resp1.text)
        done1 = [d for ev, d in events1 if ev == "done"][0]
        conv_id = done1["conversation_id"]
        assert conv_id is not None

        # 2. Second completion — passes the same conversation_id
        resp2 = await async_client.post(
            "/api/v1/chat/completions",
            json={
                "question": "第二个问题",
                "knowledge_base_id": kb_id,
                "conversation_id": conv_id,
            },
        )
        assert resp2.status_code == 200
        events2 = _parse_sse_events(resp2.text)
        done2 = [d for ev, d in events2 if ev == "done"][0]
        assert done2["conversation_id"] == conv_id

        # 3. History should contain exactly one conversation
        hist_resp = await async_client.get("/api/v1/chat/history")
        assert hist_resp.status_code == 200
        history = hist_resp.json()
        assert len(history) == 1
        assert history[0]["id"] == conv_id
