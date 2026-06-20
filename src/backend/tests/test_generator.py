import pytest
from unittest.mock import AsyncMock, patch
from app.rag.generator import Generator


def test_build_prompt():
    """_build_prompt should format context documents and query into a structured prompt."""
    gen = Generator.__new__(Generator)
    context = [{"content": "年假按工作年限计算", "document_name": "员工手册.pdf", "chunk_id": "c1"}]
    prompt = gen._build_prompt("年假如何计算？", context)
    assert "年假如何计算" in prompt
    assert "员工手册.pdf" in prompt
    assert "年假按工作年限计算" in prompt
    assert "## 参考文档内容" in prompt
    assert "## 用户问题" in prompt
    assert "## 回答（含引用标注）" in prompt


@pytest.mark.asyncio
async def test_generate_stream():
    """generate() should stream tokens from OllamaClient.chat_stream."""
    async def _fake_stream():
        for item in ["答案", "内容"]:
            yield item

    with patch("app.rag.generator.OllamaClient") as MockOllama:
        mock_client = MockOllama.return_value
        mock_client.chat_stream.return_value = _fake_stream()

        gen = Generator.__new__(Generator)
        gen._client = mock_client

        chunks = []
        async for chunk in gen.generate("问题", [{"content": "内容", "document_name": "a.pdf", "chunk_id": "1"}]):
            chunks.append(chunk)

        assert len(chunks) == 2
        assert chunks == ["答案", "内容"]


@pytest.mark.asyncio
async def test_generate_uses_system_prompt():
    """generate() should pass the SYSTEM_PROMPT as the system parameter to chat_stream."""
    async def _fake_stream():
        yield "测试"
        return

    with patch("app.rag.generator.OllamaClient") as MockOllama:
        mock_client = MockOllama.return_value
        mock_client.chat_stream.return_value = _fake_stream()

        gen = Generator.__new__(Generator)
        gen._client = mock_client

        chunks = []
        async for chunk in gen.generate("问题", [{"content": "内容", "document_name": "a.pdf", "chunk_id": "1"}]):
            chunks.append(chunk)

        # Verify chat_stream was called with the SYSTEM_PROMPT
        call_args = mock_client.chat_stream.call_args
        assert call_args is not None
        system_arg = call_args[1].get("system")
        assert system_arg == Generator.SYSTEM_PROMPT
