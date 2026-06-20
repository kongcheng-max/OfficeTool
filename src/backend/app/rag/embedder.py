from FlagEmbedding import FlagModel
from app.config import settings


class Embedder:
    QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："

    def __init__(self, model_name: str | None = None, device: str | None = None, use_fp16: bool | None = None):
        self.model_name = model_name or settings.embedding_model
        self.dimension = settings.embedding_dimension
        self.device = device or settings.embedding_device
        self.use_fp16 = use_fp16 if use_fp16 is not None else settings.embedding_use_fp16
        self.model = FlagModel(
            model_name_or_path=self.model_name,
            query_instruction_for_retrieval=self.QUERY_INSTRUCTION,
            use_fp16=self.use_fp16,
        )

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(texts)
        return vectors.tolist() if hasattr(vectors, "tolist") else list(vectors)

    async def embed_query(self, query: str) -> list[float]:
        vector = self.model.encode_queries([query])
        return vector[0].tolist() if hasattr(vector[0], "tolist") else list(vector[0])
