from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.core import storage as storage_module
from app.core.storage import StorageService
from app.core.milvus import MilvusManager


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
        pass  # Milvus not available — non-blocking for dev/test

    yield
    # Shutdown: nothing to clean up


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

app.include_router(health_router)
app.include_router(chat_router)
app.include_router(document_router)
app.include_router(kb_router)
