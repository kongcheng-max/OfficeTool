import json
import re

from app.config import settings
from app.core.ollama import OllamaClient


class QueryRewriter:
    """LLM-based query rewriting for improved retrieval recall."""

    REWRITE_PROMPT = """你是一个查询改写助手。将用户的问题改写为更适合文档检索的形式。
规则：
1. 保持原意不变
2. 用正式、标准的企业用语表达
3. 扩展缩写词和简称
4. 返回纯 JSON，不要包含 markdown 代码块标记，格式如下：
{"rewritten": "改写后文本", "alternatives": ["备选1", "备选2"]}"""

    def __init__(self, ollama_client: OllamaClient | None = None):
        self.client = ollama_client or OllamaClient()

    async def rewrite(self, question: str) -> dict:
        """Returns {original, rewritten, alternatives}"""
        if not settings.rewrite_enabled:
            return {
                "original": question,
                "rewritten": question,
                "alternatives": [],
            }
        try:
            response = await self.client.chat(question, system=self.REWRITE_PROMPT, temperature=settings.rewrite_temperature)
            # Strip markdown code fences if present
            cleaned = response.strip()
            cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
            cleaned = re.sub(r'\s*```$', '', cleaned)
            result = json.loads(cleaned)
            return {
                "original": question,
                "rewritten": result.get("rewritten", question),
                "alternatives": result.get("alternatives", []),
            }
        except Exception:
            # Fallback: return original question unchanged
            return {
                "original": question,
                "rewritten": question,
                "alternatives": [],
            }
