from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置，从 .env 和环境变量加载"""

    # App
    app_env: str = "development"
    app_debug: bool = True
    app_version: str = "0.1.0"
    secret_key: str = "change-me-in-production"

    # PostgreSQL
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "officetool"
    postgres_user: str = "officetool"
    postgres_password: str = "changeme123"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # MinIO
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "documents"
    minio_secure: bool = False

    # Milvus
    milvus_host: str = "milvus-standalone"
    milvus_port: int = 19530
    milvus_collection: str = "documents"

    # RAGFlow
    ragflow_api_url: str = "http://ragflow-server:9380"
    ragflow_api_key: str = ""

    # ===== Phase 02 =====

    # Ollama (Windows host)
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen2.5:latest"
    ollama_temperature: float = 0.1
    ollama_max_tokens: int = 2048

    # Embedding (BGE-large-zh)
    embedding_model: str = "BAAI/bge-large-zh-v1.5"
    embedding_dimension: int = 1024
    embedding_device: str = "cpu"
    embedding_use_fp16: bool = True

    # Chunking
    chunk_size: int = 512
    chunk_overlap: int = 64

    # Retrieval
    retrieval_top_k: int = 5
    retrieval_rrf_k: int = 60
    retrieval_vector_weight: float = 0.7
    retrieval_bm25_weight: float = 0.3
    retrieval_top_k_per_method: int = 20

    # ===== Phase 03 Round 1 =====
    max_versions: int = 10
    batch_max_files: int = 50
    rewrite_enabled: bool = True
    rewrite_temperature: float = 0.05
    dashboard_top_questions: int = 10

    # ===== Phase 03 Round 2 — Knowledge Graph =====
    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "changeme123"
    graph_enabled: bool = True
    graph_extraction_enabled: bool = True
    retrieval_graph_weight: float = 0.15
    graph_top_k: int = 5

    # ===== Phase 03 Round 2 — Knowledge Graph (cont.) =====
    @property
    def default_entity_types(self) -> list[str]:
        return ["person", "organization", "date", "amount", "document_id"]

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
