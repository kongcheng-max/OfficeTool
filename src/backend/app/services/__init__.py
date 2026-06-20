try:
    from app.services.ingestion import IngestionService  # noqa: F401
except ImportError:
    IngestionService = None  # type: ignore[assignment]

__all__ = ["IngestionService"]
