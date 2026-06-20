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

    # RAGFlow
    ragflow_api_url: str = "http://ragflow-server:9380"
    ragflow_api_key: str = ""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }


settings = Settings()
