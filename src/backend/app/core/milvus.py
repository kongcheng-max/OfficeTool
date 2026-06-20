from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, utility
from app.config import settings


class MilvusManager:
    def __init__(self, host: str | None = None, port: str | None = None):
        self.host = host or settings.milvus_host
        self.port = port or str(settings.milvus_port)

    async def ensure_collection(self, name: str, dimension: int) -> Collection:
        connections.connect(host=self.host, port=self.port)
        if utility.has_collection(name):
            coll = Collection(name)
            coll.load()
            return coll

        schema = CollectionSchema(fields=[
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=64),
            FieldSchema(name="document_id", dtype=DataType.VARCHAR, max_length=64),
            FieldSchema(name="knowledge_base_id", dtype=DataType.VARCHAR, max_length=64),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dimension),
            FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=65535),
        ], description="OfficeTool document chunks")

        coll = Collection(name=name, schema=schema)
        index_params = {"index_type": "HNSW", "metric_type": "COSINE", "params": {"M": 16, "efConstruction": 200}}
        coll.create_index(field_name="embedding", index_params=index_params)
        coll.load()
        return coll

    async def insert(self, collection_name: str, vectors: list[list[float]], chunk_ids: list[str],
                     document_ids: list[str], kb_ids: list[str], texts: list[str]) -> list[int]:
        coll = Collection(collection_name)
        data = [vectors, chunk_ids, document_ids, kb_ids, texts]
        mr = coll.insert(data)
        return mr.primary_keys

    async def search(self, collection_name: str, query_vector: list[float], top_k: int = 20,
                     kb_id: str | None = None) -> list[dict]:
        coll = Collection(collection_name)
        search_params = {"metric_type": "COSINE", "params": {"ef": 100}}
        expr = f'knowledge_base_id == "{kb_id}"' if kb_id else None
        results = coll.search([query_vector], anns_field="embedding", param=search_params,
                              limit=top_k, expr=expr, output_fields=["chunk_id", "document_id", "text"])
        return [
            {"chunk_id": hit.entity.get("chunk_id"), "score": hit.score,
             "content": hit.entity.get("text"), "document_id": hit.entity.get("document_id")}
            for hit in results[0]
        ]
