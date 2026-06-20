import pytest
from app.rag.chunker import Chunker


def test_chunker_splits_text():
    chunker = Chunker(chunk_size=512, chunk_overlap=64)
    text = "第一段内容。" * 50
    chunks = chunker.split(text)
    assert len(chunks) >= 1
    for c in chunks:
        assert "index" in c
        assert "content" in c
        assert "token_count" in c
        assert c["token_count"] <= 520  # tolerance


def test_chunker_preserves_sentence_boundary():
    chunker = Chunker(chunk_size=512, chunk_overlap=64)
    text = "这是第一句。这是第二句。这是第三句。"
    chunks = chunker.split(text)
    assert len(chunks) >= 1
    assert "。" in chunks[0]["content"]


def test_chunker_short_text():
    chunker = Chunker(chunk_size=512, chunk_overlap=64)
    chunks = chunker.split("短文本")
    assert len(chunks) == 1
    assert chunks[0]["index"] == 0
