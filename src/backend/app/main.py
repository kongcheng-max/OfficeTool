import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.core import storage as storage_module
from app.core.storage import StorageService
from app.core.milvus import MilvusManager
from app.core.database import async_session_factory

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    # Startup: initialise StorageService singleton
    storage_module.storage_service = StorageService()
    await storage_module.storage_service.ensure_bucket()

    # Startup: ensure Milvus collection exists
    try:
        milvus = MilvusManager()
        await milvus.ensure_collection(settings.milvus_collection, settings.embedding_dimension)
    except Exception:
        logger.warning("Milvus not available — collection may not exist", exc_info=True)

    # Startup: initialise shared RAG components (heavy imports — optional for dev/test)
    try:
        from app.rag.embedder import Embedder
        from app.rag.retriever import Retriever
        from app.rag.graph_retriever import GraphRetriever

        application.state.embedder = Embedder()
        application.state.rag_milvus = MilvusManager()
        application.state.retriever = Retriever(
            embedder=application.state.embedder,
            milvus_client=application.state.rag_milvus,
            pg_session_factory=async_session_factory,
            graph_retriever=GraphRetriever(
                neo4j_client=application.state.neo4j if hasattr(application.state, 'neo4j') else None,
            ) if hasattr(application.state, 'neo4j') else None,
        )
        logger.info("RAG components initialised on app.state")
    except Exception:
        logger.warning(
            "Failed to initialise RAG components — they will be unavailable",
            exc_info=True,
        )

    # Startup: Neo4j graph database
    try:
        from app.core.neo4j import Neo4jClient

        neo4j = Neo4jClient()
        await neo4j.ensure_indexes()
        application.state.neo4j = neo4j
        logger.info("Neo4j connected and indexes ensured")

        # Wire graph_retriever into the existing Retriever (constructed earlier
        # before Neo4j was available, so its graph_retriever field was None).
        if hasattr(application.state, 'retriever') and application.state.retriever:
            from app.rag.graph_retriever import GraphRetriever
            application.state.retriever.graph_retriever = GraphRetriever(
                neo4j_client=application.state.neo4j
            )
            logger.info("GraphRetriever wired to app.state.retriever")
    except Exception:
        logger.warning("Neo4j not available — graph features disabled", exc_info=True)

    yield
    # Shutdown: close connections
    neo4j_client = getattr(application.state, 'neo4j', None)
    if neo4j_client:
        await neo4j_client.close()



app = FastAPI(
    title="OfficeTool API",
    version=settings.app_version,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Return structured error dicts at top level (matching ErrorResponse schema)."""
    if isinstance(exc.detail, dict):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


# Register routers
from app.api.health import router as health_router  # noqa: E402
from app.api.v1.chat import router as chat_router  # noqa: E402
from app.api.v1.documents import router as document_router  # noqa: E402
from app.api.v1.knowledge_bases import router as kb_router  # noqa: E402
from app.api.v1.tags import router as tags_router  # noqa: E402
from app.api.v1.versions import router as versions_router  # noqa: E402
from app.api.v1.dashboard import router as dashboard_router  # noqa: E402
from app.api.v1.batch import router as batch_router  # noqa: E402
from app.api.v1.feedback import router as feedback_router  # noqa: E402
from app.api.v1.graph import router as graph_router  # noqa: E402

app.include_router(health_router)
app.include_router(chat_router)
app.include_router(document_router)
app.include_router(kb_router)
app.include_router(tags_router)
app.include_router(versions_router)
app.include_router(dashboard_router)
app.include_router(batch_router)
app.include_router(feedback_router)
app.include_router(graph_router)
