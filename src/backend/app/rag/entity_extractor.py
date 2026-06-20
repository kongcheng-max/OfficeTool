import json
import logging
import re

from app.core.ollama import OllamaClient

logger = logging.getLogger(__name__)


class EntityExtractor:
    """LLM-based entity and relation extraction from document text.

    Sends a single Ollama chat request that returns a JSON blob containing
    both extracted entities and their relations.  Text longer than 4000 chars
    is truncated (head 3000 + tail 1000) to stay within LLM context limits.
    """

    EXTRACT_PROMPT = """你是一个实体和关系抽取助手。从以下文档文本中抽取关键实体和它们之间的关系。

需要抽取的实体类型：{entity_types}

返回纯 JSON（不要用 markdown 代码块包裹），格式如下：
{{
  "entities": [
    {{"name": "实体名称", "type": "实体类型"}}
  ],
  "relations": [
    {{"subject": "主体实体名", "relation": "关系名称", "object": "客体实体名"}}
  ]
}}

规则：
1. 实体名称必须精确（不留空白、不缩写），类型必须是上面列出的类型之一
2. 关系描述用简短动词短语（如 "签订于"、"属于"、"引用"、"修订"、"包含"、"大于"）
3. 只返回有明确依据的实体和关系，不要猜测
4. 避免重复 — 同名的同类型实体只出现一次"""

    MAX_TEXT_LEN = 4000

    def __init__(self, ollama_client: OllamaClient | None = None):
        self.client = ollama_client or OllamaClient()

    async def extract(self, text: str, entity_types: list[str]) -> dict:
        """Extract entities and relations from *text*.

        Returns ``{"entities": [...], "relations": [...]}`` on success,
        or empty lists on any failure.
        """
        from app.config import settings
        types_str = "、".join(entity_types) if entity_types else (
            "、".join(settings.default_entity_types)
        )
        system_prompt = self.EXTRACT_PROMPT.format(entity_types=types_str)

        # Truncate long texts
        if len(text) > self.MAX_TEXT_LEN:
            half = self.MAX_TEXT_LEN // 2
            text = text[:half] + "\n…(中间内容省略)…\n" + text[-half:]

        prompt = f"文档文本：\n{text}"

        try:
            response = await self.client.chat(prompt, system=system_prompt, temperature=0.05)
            cleaned = response.strip()
            cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
            cleaned = re.sub(r'\s*```$', '', cleaned)
            result = json.loads(cleaned)
            return {
                "entities": result.get("entities", []),
                "relations": result.get("relations", []),
            }
        except Exception:
            logger.debug("Entity extraction failed — returning empty result", exc_info=True)
            return {"entities": [], "relations": []}
