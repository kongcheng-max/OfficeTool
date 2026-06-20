import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.core.milvus import MilvusManager


@pytest.mark.asyncio
async def test_ensure_collection_creates():
    with (
        patch("app.core.milvus.connections") as mock_conn,
        patch("app.core.milvus.Collection") as MockColl,
        patch("app.core.milvus.utility") as mock_util,
    ):
        mock_util.has_collection.return_value = False
        mock_coll = MagicMock()
        MockColl.return_value = mock_coll

        mgr = MilvusManager(host="localhost", port="19530")
        await mgr.ensure_collection("test_coll", 1024)

        mock_util.has_collection.assert_called_once_with("test_coll")
        MockColl.assert_called_once()


@pytest.mark.asyncio
async def test_ensure_collection_skips_when_exists():
    with (
        patch("app.core.milvus.connections"),
        patch("app.core.milvus.Collection") as MockColl,
        patch("app.core.milvus.utility") as mock_util,
    ):
        mock_util.has_collection.return_value = True
        mock_coll = MagicMock()
        MockColl.return_value = mock_coll

        mgr = MilvusManager(host="localhost", port="19530")
        await mgr.ensure_collection("existing", 1024)

        # Should have called Collection(name) for existing collection, not created a new one
        mock_util.has_collection.assert_called_once_with("existing")
        MockColl.assert_called_once_with("existing")


@pytest.mark.asyncio
async def test_insert_vectors():
    with (
        patch("app.core.milvus.Collection") as MockColl,
    ):
        mock_coll = MagicMock()
        mock_coll.insert.return_value = MagicMock(primary_keys=[1, 2, 3])
        MockColl.return_value = mock_coll

        mgr = MilvusManager(host="localhost", port="19530")
        pks = await mgr.insert(
            collection_name="test_coll",
            vectors=[[0.1] * 1024, [0.2] * 1024, [0.3] * 1024],
            chunk_ids=["c1", "c2", "c3"],
            document_ids=["d1", "d2", "d3"],
            kb_ids=["kb1", "kb1", "kb1"],
            texts=["text1", "text2", "text3"],
        )

        MockColl.assert_called_once_with("test_coll")
        mock_coll.insert.assert_called_once()
        assert pks == [1, 2, 3]


@pytest.mark.asyncio
async def test_search_vectors():
    with (
        patch("app.core.milvus.Collection") as MockColl,
    ):
        mock_coll = MagicMock()

        # Build mock search results that mimic pymilvus HitResult structure
        hit1 = MagicMock()
        hit1.entity.get.side_effect = lambda key: {
            "chunk_id": "c1",
            "document_id": "d1",
            "text": "text content 1",
        }[key]
        hit1.score = 0.95

        hit2 = MagicMock()
        hit2.entity.get.side_effect = lambda key: {
            "chunk_id": "c2",
            "document_id": "d2",
            "text": "text content 2",
        }[key]
        hit2.score = 0.85

        # search() returns list[SearchResult], each SearchResult has hits
        search_result = MagicMock()
        search_result.__iter__.return_value = iter([hit1, hit2])
        search_result.__getitem__.side_effect = lambda idx: [hit1, hit2] if idx == 0 else []
        mock_coll.search.return_value = search_result

        MockColl.return_value = mock_coll

        mgr = MilvusManager(host="localhost", port="19530")
        results = await mgr.search(
            collection_name="test_coll",
            query_vector=[0.1] * 1024,
            top_k=5,
        )

        MockColl.assert_called_once_with("test_coll")
        mock_coll.search.assert_called_once()
        assert len(results) == 2
        assert results[0]["chunk_id"] == "c1"
        assert results[0]["score"] == 0.95
        assert results[0]["content"] == "text content 1"
        assert results[0]["document_id"] == "d1"


@pytest.mark.asyncio
async def test_search_with_kb_filter():
    with (
        patch("app.core.milvus.Collection") as MockColl,
    ):
        mock_coll = MagicMock()
        mock_coll.search.return_value = [[]]
        MockColl.return_value = mock_coll

        mgr = MilvusManager(host="localhost", port="19530")
        results = await mgr.search(
            collection_name="test_coll",
            query_vector=[0.1] * 1024,
            top_k=10,
            kb_id="kb-001",
        )

        # Verify expr filter was passed for knowledge_base_id
        call_kwargs = mock_coll.search.call_args.kwargs
        assert call_kwargs["expr"] == 'knowledge_base_id == "kb-001"'
        assert results == []
