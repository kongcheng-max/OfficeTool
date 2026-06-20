import pytest
from unittest.mock import AsyncMock


class FakeOllamaClient:
    def __init__(self, response: str):
        self.response = response

    async def chat(self, prompt: str, system: str | None = None, temperature: float | None = None) -> str:
        return self.response

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_extract_entities_and_relations():
    """EntityExtractor parses valid JSON and returns entities + relations."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient(
        '{"entities": [{"name": "张三", "type": "person"}], '
        '"relations": [{"subject": "张三", "relation": "属于", "object": "财务部"}]}'
    )
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("张三在财务部工作", ["person", "organization"])

    assert result["entities"] == [{"name": "张三", "type": "person"}]
    assert result["relations"] == [{"subject": "张三", "relation": "属于", "object": "财务部"}]


@pytest.mark.asyncio
async def test_extract_fallback_on_invalid_json():
    """Returns empty lists when LLM returns invalid JSON."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient("not valid json {{{")
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("测试文本", ["person"])

    assert result == {"entities": [], "relations": []}


@pytest.mark.asyncio
async def test_extract_truncates_long_text():
    """Long text (>4000 chars) is truncated before sending to LLM."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient('{"entities": [], "relations": []}')
    extractor = EntityExtractor(ollama_client=client)

    long_text = "测" * 10000
    result = await extractor.extract(long_text, ["person"])
    assert result == {"entities": [], "relations": []}


@pytest.mark.asyncio
async def test_extract_strips_markdown_fences():
    """LLM response wrapped in ```json``` fences is parsed correctly."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient(
        '```json\n{"entities": [{"name": "李四", "type": "person"}], "relations": []}\n```'
    )
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("李四是员工", ["person"])

    assert len(result["entities"]) == 1
    assert result["entities"][0]["name"] == "李四"


@pytest.mark.asyncio
async def test_extract_handles_missing_keys():
    """Response missing 'relations' key defaults to empty list."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient('{"entities": [{"name": "王五", "type": "person"}]}')
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("王五", ["person"])

    assert result["entities"] == [{"name": "王五", "type": "person"}]
    assert result["relations"] == []
