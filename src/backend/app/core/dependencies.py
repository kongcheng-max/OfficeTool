"""FastAPI dependency injection functions for shared application state.

Heavy RAG components (Embedder, MilvusManager, Retriever) are initialised once
in the FastAPI lifespan and stored on app.state.  These dependency functions
retrieve them per-request so route handlers don't need to know about app.state.
"""

from fastapi import Request


async def get_embedder(request: Request):
    """Retrieve the shared Embedder from app state (initialised at startup)."""
    return request.app.state.embedder


async def get_retriever(request: Request):
    """Retrieve the shared Retriever from app state (initialised at startup)."""
    return request.app.state.retriever
