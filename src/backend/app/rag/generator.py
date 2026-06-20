from typing import AsyncIterator

from app.core.ollama import OllamaClient
from app.config import settings


class Generator:
    SYSTEM_PROMPT = (
        "你是企业文档知识助手。基于提供的文档内容回答问题。\n\n"
        "规则：\n"
        "1. 每个答案必须标注信息来源（文档名称、段落内容）\n"
        "2. 如果文档中没有相关信息，明确回答「未在文档中找到相关信息」\n"
        "3. 不要编造文档中不存在的内容\n"
        "4. 回答应简洁、专业、结构化"
    )

    def __init__(self, ollama_client: OllamaClient | None = None):
        self._client = ollama_client or OllamaClient()
        self.model = settings.ollama_model

    async def generate(
        self, query: str, context: list[dict], history: list[dict] | None = None
    ) -> AsyncIterator[str]:
        prompt = self._build_prompt(query, context)
        async for token in self._client.chat_stream(prompt, system=self.SYSTEM_PROMPT):
            yield token

    def _build_prompt(self, query: str, context: list[dict]) -> str:
        context_lines = []
        for i, ctx in enumerate(context, 1):
            context_lines.append(
                f"[{i}] 来源: {ctx.get('document_name', '未知')}\n"
                f"    内容: {ctx.get('content', '')}"
            )
        context_text = "\n\n".join(context_lines)
        return (
            f"## 参考文档内容\n\n{context_text}\n\n"
            f"## 用户问题\n{query}\n\n"
            f"## 回答（含引用标注）"
        )

    async def close(self):
        await self._client.close()
